from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import (
    LoginView,
    LogoutView,
    PasswordResetCompleteView,
    PasswordResetConfirmView,
    PasswordResetDoneView,
    PasswordResetView,
)
from django.db import transaction
from django.db.models.deletion import ProtectedError
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.views.decorators.http import require_POST

from accounts.decorators import admin_required
from accounts.forms import (
    AdminUserCreateForm,
    AdminUserEditForm,
    FacultySafeProfileForm,
    StudentSafeProfileForm,
    StyledAuthenticationForm,
    StyledPasswordResetForm,
    StyledSetPasswordForm,
    FacultyRegistrationForm,
    StudentRegistrationForm,
)
from accounts.models import FacultyProfile, StudentProfile, User
from audit.models import AuditLog
from audit.services import log_audit_event
from attendance.models import AttendanceRecord


class CustomLoginView(LoginView):
    template_name = "accounts/login.html"
    authentication_form = StyledAuthenticationForm
    redirect_authenticated_user = True


class CustomLogoutView(LogoutView):
    next_page = reverse_lazy("accounts:login")


class CustomPasswordResetView(PasswordResetView):
    template_name = "accounts/password_reset_form.html"
    email_template_name = "accounts/password_reset_email.txt"
    html_email_template_name = "accounts/password_reset_email.html"
    subject_template_name = "accounts/password_reset_subject.txt"
    form_class = StyledPasswordResetForm
    success_url = reverse_lazy("accounts:password_reset_done")


class CustomPasswordResetDoneView(PasswordResetDoneView):
    template_name = "accounts/password_reset_done.html"


class CustomPasswordResetConfirmView(PasswordResetConfirmView):
    template_name = "accounts/password_reset_confirm.html"
    form_class = StyledSetPasswordForm
    success_url = reverse_lazy("accounts:password_reset_complete")


class CustomPasswordResetCompleteView(PasswordResetCompleteView):
    template_name = "accounts/password_reset_complete.html"


@login_required
def profile_view(request):
    user: User = request.user
    student_profile = getattr(user, "student_profile", None)
    faculty_profile = getattr(user, "faculty_profile", None)

    if user.role == User.Role.STUDENT and student_profile is not None:
        if request.method == "POST":
            form = StudentSafeProfileForm(request.POST)
            if form.is_valid():
                user.first_name = form.cleaned_data["first_name"].strip()
                user.last_name = form.cleaned_data["last_name"].strip()
                user.email = form.cleaned_data["email"].strip()
                user.save(update_fields=["first_name", "last_name", "email"])

                student_profile.phone = form.cleaned_data["phone"].strip()
                student_profile.guardian_contact = form.cleaned_data["guardian_contact"].strip()
                student_profile.save(update_fields=["phone", "guardian_contact", "updated_at"])
                messages.success(request, "Your profile contact details have been updated.")
                return redirect("accounts:profile")
        else:
            form = StudentSafeProfileForm(
                initial={
                    "first_name": user.first_name,
                    "last_name": user.last_name,
                    "email": user.email,
                    "phone": student_profile.phone,
                    "guardian_contact": student_profile.guardian_contact,
                }
            )
    else:
        if request.method == "POST":
            form = FacultySafeProfileForm(request.POST)
            if form.is_valid():
                user.first_name = form.cleaned_data["first_name"].strip()
                user.last_name = form.cleaned_data["last_name"].strip()
                user.email = form.cleaned_data["email"].strip()
                user.save(update_fields=["first_name", "last_name", "email"])
                if faculty_profile is not None:
                    faculty_profile.department = form.cleaned_data["department"].strip()
                    faculty_profile.phone = form.cleaned_data["phone"].strip()
                    faculty_profile.save(update_fields=["department", "phone", "updated_at"])
                messages.success(request, "Profile updated successfully.")
                return redirect("accounts:profile")
        else:
            form = FacultySafeProfileForm(
                initial={
                    "first_name": user.first_name,
                    "last_name": user.last_name,
                    "email": user.email,
                    "department": faculty_profile.department if faculty_profile else "",
                    "phone": faculty_profile.phone if faculty_profile else "",
                }
            )

    return render(
        request,
        "accounts/profile.html",
        {
            "form": form,
            "student_profile": student_profile,
            "faculty_profile": faculty_profile,
        },
    )



@admin_required
def user_list_view(request):
    status_filter = request.GET.get("status", "").strip()
    query = request.GET.get("q", "").strip()

    # Admin can manage Faculty accounts only.
    users_qs = User.objects.select_related("faculty_profile").filter(
        role=User.Role.FACULTY
    )

    if status_filter == "active":
        users_qs = users_qs.filter(is_active=True)
    elif status_filter == "inactive":
        users_qs = users_qs.filter(is_active=False)

    if query:
        users_qs = users_qs.filter(
            Q(username__icontains=query)
            | Q(first_name__icontains=query)
            | Q(last_name__icontains=query)
            | Q(email__icontains=query)
            | Q(faculty_profile__faculty_code__icontains=query)
        )

    return render(
        request,
        "accounts/user_list.html",
        {
            "users_list": users_qs,
            "status_filter": status_filter,
            "query": query,
            "role_choices": [(User.Role.FACULTY, "Faculty")],
        },
    )



@admin_required
def user_create_view(request):
    if request.method == "POST":
        form = AdminUserCreateForm(request.POST)
        if form.is_valid():
            data = form.cleaned_data

            with transaction.atomic():
                new_user = User.objects.create_user(
                    username=data["username"],
                    password=data["password"],
                    first_name=data["first_name"].strip(),
                    last_name=data["last_name"].strip(),
                    email=data["email"].strip(),
                    role=User.Role.FACULTY,
                    is_active=data["is_active"],
                )

                FacultyProfile.objects.create(
                    user=new_user,
                    faculty_code=data["faculty_code"].strip(),
                    department=data["department"].strip(),
                    phone=data["phone"].strip(),
                )

            log_audit_event(
                event_type=AuditLog.EventType.USER_CREATED,
                summary=f"Created Faculty account {new_user.username}",
                actor=request.user,
                related_object_type="User",
                related_object_id=new_user.id,
                details={
                    "username": new_user.username,
                    "role": User.Role.FACULTY,
                },
                request=request,
            )

            messages.success(
                request,
                f"Faculty account '{new_user.username}' created successfully."
            )
            return redirect("accounts:user_list")
    else:
        form = AdminUserCreateForm()

    return render(
        request,
        "accounts/user_form.html",
        {"form": form, "mode": "create"},
    )


@admin_required
def user_edit_view(request, user_id: int):
    target_user = get_object_or_404(
        User,
        pk=user_id,
        role=User.Role.FACULTY,
    )

    faculty_profile = get_object_or_404(
        FacultyProfile,
        user=target_user,
    )

    if request.method == "POST":
        form = AdminUserEditForm(
            request.POST,
            user_instance=target_user,
        )

        if form.is_valid():
            data = form.cleaned_data

            with transaction.atomic():
                target_user.first_name = data["first_name"].strip()
                target_user.last_name = data["last_name"].strip()
                target_user.email = data["email"].strip()
                target_user.is_active = data["is_active"]

                if data["new_password"]:
                    target_user.set_password(data["new_password"])

                target_user.save()

                faculty_profile.faculty_code = data["faculty_code"].strip()
                faculty_profile.department = data["department"].strip()
                faculty_profile.phone = data["phone"].strip()
                faculty_profile.save()

            log_audit_event(
                event_type=AuditLog.EventType.USER_UPDATED,
                summary=f"Updated Faculty account {target_user.username}",
                actor=request.user,
                related_object_type="User",
                related_object_id=target_user.id,
                details={
                    "username": target_user.username,
                    "role": User.Role.FACULTY,
                    "is_active": target_user.is_active,
                },
                request=request,
            )

            messages.success(
                request,
                f"Faculty '{target_user.username}' updated successfully."
            )
            return redirect("accounts:user_list")

    else:
        form = AdminUserEditForm(
            user_instance=target_user,
            initial={
                "first_name": target_user.first_name,
                "last_name": target_user.last_name,
                "email": target_user.email,
                "role": User.Role.FACULTY,
                "is_active": target_user.is_active,
                "faculty_code": faculty_profile.faculty_code,
                "department": faculty_profile.department,
                "phone": faculty_profile.phone,
            },
        )

    return render(
        request,
        "accounts/user_form.html",
        {
            "form": form,
            "mode": "edit",
            "target_user": target_user,
        },
    )

@admin_required
@require_POST
def user_toggle_active_view(request, user_id: int):
    target_user = get_object_or_404(
        User,
        pk=user_id,
        role=User.Role.FACULTY,
    )

    if target_user.id == request.user.id:
        messages.error(
            request,
            "You cannot deactivate your own account."
        )
        return redirect("accounts:user_list")

    target_user.is_active = not target_user.is_active
    target_user.save(update_fields=["is_active"])

    state = "activated" if target_user.is_active else "deactivated"

    log_audit_event(
        event_type=AuditLog.EventType.USER_UPDATED,
        summary=f"Faculty {target_user.username} {state}",
        actor=request.user,
        related_object_type="User",
        related_object_id=target_user.id,
        details={
            "username": target_user.username,
            "role": User.Role.FACULTY,
            "is_active": target_user.is_active,
        },
        request=request,
    )

    messages.success(
        request,
        f"Faculty '{target_user.username}' has been {state}."
    )
    return redirect("accounts:user_list")

def faculty_register_view(request):
    if request.method == "POST":
        form = FacultyRegistrationForm(request.POST)

        if form.is_valid():
            with transaction.atomic():
                user = User.objects.create_user(
                    username=form.cleaned_data["username"],
                    email=form.cleaned_data["email"],
                    first_name=form.cleaned_data["first_name"],
                    password=form.cleaned_data["password"],
                    role=User.Role.FACULTY,
                )

                FacultyProfile.objects.create(
                    user=user,
                    faculty_code=form.cleaned_data["faculty_code"],
                    department=form.cleaned_data.get("department", ""),
                    phone=form.cleaned_data.get("phone", ""),
                )

            messages.success(
                request,
                "Faculty registration successful! Please login."
            )
            return redirect("accounts:login")

    else:
        form = FacultyRegistrationForm()

    return render(
        request,
        "accounts/faculty_register.html",
        {"form": form}
    )


def student_register_view(request):
    if request.method == "POST":
        form = StudentRegistrationForm(request.POST)

        if form.is_valid():
            with transaction.atomic():
                user = User.objects.create_user(
                    username=form.cleaned_data["username"],
                    email=form.cleaned_data["email"],
                    first_name=form.cleaned_data["first_name"],
                    password=form.cleaned_data["password"],
                    role=User.Role.STUDENT,
                )

                StudentProfile.objects.create(
                    user=user,
                    student_number=form.cleaned_data["student_number"],
                    roll_number=form.cleaned_data.get("roll_number", ""),
                    classroom=form.cleaned_data.get("classroom"),
                    phone=form.cleaned_data.get("phone", ""),
                    is_approved=False,
                )

            messages.success(
                request,
                "Registration submitted successfully! Please wait for Faculty approval before logging in."
            )
            return redirect("accounts:login")

    else:
        form = StudentRegistrationForm()

    return render(
        request,
        "accounts/student_register.html",
        {"form": form}
    )
@admin_required
@require_POST
def user_delete_view(request, user_id: int):

    try:
        with transaction.atomic():

            target_user = get_object_or_404(
                User.objects.select_for_update(),
                pk=user_id,
                role=User.Role.FACULTY,
            )

            # Admin cannot delete their own account
            if target_user.id == request.user.id:
                messages.error(
                    request,
                    "You cannot delete your own account."
                )
                return redirect("accounts:user_list")

            # Faculty must be inactive before deletion
            if target_user.is_active:
                messages.error(
                    request,
                    "Please deactivate the faculty account first."
                )
                return redirect("accounts:user_list")

            faculty_profile = getattr(
                target_user,
                "faculty_profile",
                None
            )

            if faculty_profile is None:
                messages.error(
                    request,
                    "Faculty profile not found."
                )
                return redirect("accounts:user_list")

            # Save details before deletion
            username = target_user.username
            deleted_user_id = target_user.id

            # Remove faculty subject assignments
            faculty_profile.assignments.all().delete()

            # Remove faculty profile
            # Attendance sessions are preserved using SET_NULL
            faculty_profile.delete()

            # Permanently delete user account
            target_user.delete()

            # Save audit log
            log_audit_event(
                event_type=AuditLog.EventType.USER_DELETED,
                summary="Permanently deleted a faculty account.",
                actor=request.user,
                related_object_type="User",
                related_object_id=deleted_user_id,
                details={
                    "role": User.Role.FACULTY,
                    "deleted_by": request.user.username,
                },
                request=request,
            )

    except ProtectedError:
        messages.error(
            request,
            "Cannot delete faculty because other protected "
            "records are linked to this account."
        )
        return redirect("accounts:user_list")

    messages.success(
        request,
        f"Faculty '{username}' permanently deleted successfully."
    )

    return redirect("accounts:user_list")