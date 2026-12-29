from attendance.models import AttendanceRecord, AttendanceSession
from accounts.models import StudentProfile, FacultyProfile, User
from audit.models import AuditLog
from audit.services import log_audit_event
from django.contrib import messages
from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from django.db.models import Exists, OuterRef
from accounts.decorators import admin_required, faculty_required
from accounts.decorators import admin_required, faculty_required
from django.db.models.deletion import ProtectedError

from academics.forms import (
    AcademicYearForm,
    BulkClassroomEnrolmentForm,
    ClassroomForm,
    FacultyAssignmentForm,
    SemesterForm,
    StudentEnrolmentForm,
    SubjectForm,
)
from academics.models import (
    AcademicYear,
    Classroom,
    FacultyAssignment,
    Semester,
    StudentEnrolment,
    Subject,
)
from accounts.decorators import admin_required
from accounts.models import StudentProfile


@admin_required
def academic_overview_view(request):
    years = AcademicYear.objects.all()
    semesters = Semester.objects.select_related("academic_year").all()
    classrooms = Classroom.objects.select_related("academic_year", "semester").all()
    subjects = Subject.objects.select_related("classroom", "classroom__semester").all()

    return render(
        request,
        "academics/overview.html",
        {
            "years": years,
            "semesters": semesters,
            "classrooms": classrooms,
            "subjects": subjects,
            "year_form": AcademicYearForm(),
            "semester_form": SemesterForm(),
            "classroom_form": ClassroomForm(),
            "subject_form": SubjectForm(),
        },
    )


@admin_required
@require_POST
def academic_year_create_view(request):
    form = AcademicYearForm(request.POST)
    if form.is_valid():
        form.save()
        messages.success(request, f"Academic year '{form.cleaned_data['name']}' created.")
    else:
        for err in form.errors.values():
            messages.error(request, err.as_text())
    return redirect("academics:overview")


@admin_required
@require_POST
def academic_year_delete_view(request, year_id):
    academic_year = get_object_or_404(AcademicYear, pk=year_id)

    try:
        academic_year.delete()
        messages.success(
            request,
            f"Academic Year '{academic_year.name}' deleted successfully."
        )
    except ProtectedError:
        messages.error(
            request,
            "This Academic Year cannot be deleted because Semesters or Classrooms are linked to it. Delete those records first."
        )

    return redirect("academics:overview")


@admin_required
@require_POST
def semester_create_view(request):
    form = SemesterForm(request.POST)
    if form.is_valid():
        form.save()
        messages.success(request, f"Semester '{form.cleaned_data['name']}' created.")
    else:
        for err in form.errors.values():
            messages.error(request, err.as_text())
    return redirect("academics:overview")


@admin_required
@require_POST
def classroom_create_view(request):
    form = ClassroomForm(request.POST)
    if form.is_valid():
        form.save()
        messages.success(request, f"Class '{form.cleaned_data['name']}' created.")
    else:
        for err in form.errors.values():
            messages.error(request, err.as_text())
    return redirect("academics:overview")


@admin_required
@require_POST
def subject_create_view(request):
    form = SubjectForm(request.POST)
    if form.is_valid():
        form.save()
        messages.success(request, f"Subject '{form.cleaned_data['code']}' created.")
    else:
        for err in form.errors.values():
            messages.error(request, err.as_text())
    return redirect("academics:overview")


@admin_required
def subject_edit_view(request, subject_id: int):
    subject = get_object_or_404(Subject, pk=subject_id)
    if request.method == "POST":
        form = SubjectForm(request.POST, instance=subject)
        if form.is_valid():
            form.save()
            messages.success(request, f"Subject '{subject.code}' updated.")
            return redirect("academics:overview")
    else:
        form = SubjectForm(instance=subject)
    return render(request, "academics/subject_form.html", {"form": form, "subject": subject})


@admin_required
def semester_edit_view(request, semester_id):
    semester = get_object_or_404(Semester, pk=semester_id)

    if request.method == "POST":
        form = SemesterForm(request.POST, instance=semester)

        if form.is_valid():
            try:
                form.save()
                messages.success(request, "Semester updated successfully.")
                return redirect("academics:overview")
            except IntegrityError:
                messages.error(request, "This semester already exists.")

    else:
        form = SemesterForm(instance=semester)

    return render(
        request,
        "academics/semester_form.html",
        {"form": form, "semester": semester},
    )


@admin_required
def classroom_edit_view(request, classroom_id):
    classroom = get_object_or_404(Classroom, pk=classroom_id)

    if request.method == "POST":
        form = ClassroomForm(request.POST, instance=classroom)

        if form.is_valid():
            try:
                form.save()
                messages.success(request, "Classroom updated successfully.")
                return redirect("academics:overview")
            except IntegrityError:
                messages.error(request, "This classroom already exists.")

    else:
        form = ClassroomForm(instance=classroom)

    return render(
        request,
        "academics/classroom_form.html",
        {"form": form, "classroom": classroom},
    )


@admin_required
@require_POST
def semester_toggle_view(request, semester_id):
    semester = get_object_or_404(Semester, pk=semester_id)

    semester.is_active = not semester.is_active
    semester.save(update_fields=["is_active"])

    status = "activated" if semester.is_active else "deactivated"
    messages.success(request, f"Semester {semester.name} {status}.")

    return redirect("academics:overview")


@admin_required
@require_POST
def classroom_toggle_view(request, classroom_id):
    classroom = get_object_or_404(Classroom, pk=classroom_id)

    classroom.is_active = not classroom.is_active
    classroom.save(update_fields=["is_active"])

    status = "activated" if classroom.is_active else "deactivated"
    messages.success(request, f"Classroom {classroom.name} {status}.")

    return redirect("academics:overview")


@admin_required
@require_POST
def subject_toggle_view(request, subject_id):
    subject = get_object_or_404(Subject, pk=subject_id)

    subject.is_active = not subject.is_active
    subject.save(update_fields=["is_active"])

    status = "activated" if subject.is_active else "deactivated"
    messages.success(request, f"Subject {subject.code} {status}.")

    return redirect("academics:overview")



@admin_required
@require_POST
def semester_delete_view(request, semester_id):
    semester = get_object_or_404(Semester, pk=semester_id)

    try:
        with transaction.atomic():

            # Step 1: Find all classrooms inside this semester.
            classroom_ids = list(
                Classroom.objects.filter(
                    semester=semester
                ).values_list("id", flat=True)
            )

            # Step 2: Find all subjects inside those classrooms.
            subject_ids = list(
                Subject.objects.filter(
                    classroom_id__in=classroom_ids
                ).values_list("id", flat=True)
            )

            # Step 3: Find all attendance sessions for those subjects.
            session_ids = list(
                AttendanceSession.objects.filter(
                    subject_id__in=subject_ids
                ).values_list("id", flat=True)
            )

            # Step 4: Delete attendance records first.
            deleted_records = AttendanceRecord.objects.filter(
                session_id__in=session_ids
            ).delete()[0]

            # Step 5: Delete attendance sessions.
            deleted_sessions = AttendanceSession.objects.filter(
                id__in=session_ids
            ).delete()[0]

            # Step 6: Delete faculty assignments.
            FacultyAssignment.objects.filter(
                subject_id__in=subject_ids
            ).delete()

            # Step 7: Delete student enrolments.
            StudentEnrolment.objects.filter(
                subject_id__in=subject_ids
            ).delete()

            # Step 8: Keep student profiles, but remove classroom links.
            updated_students = StudentProfile.objects.filter(
                classroom_id__in=classroom_ids
            ).update(classroom=None)

            # Step 9: Delete subjects.
            deleted_subjects = Subject.objects.filter(
                id__in=subject_ids
            ).delete()[0]

            # Step 10: Delete classrooms.
            deleted_classrooms = Classroom.objects.filter(
                id__in=classroom_ids
            ).delete()[0]

            # Step 11: Finally delete the semester.
            semester.delete()

        messages.success(
            request,
            f"Semester '{semester.name}' permanently deleted. "
            f"Classrooms: {deleted_classrooms}, "
            f"Subjects: {deleted_subjects}, "
            f"Sessions: {deleted_sessions}, "
            f"Attendance records: {deleted_records}. "
            f"{updated_students} student profile(s) preserved."
        )

    except (ProtectedError, IntegrityError):
        messages.error(
            request,
            "Semester deletion failed because protected linked data exists. "
            "No changes were saved."
        )

    return redirect("academics:overview")


@admin_required
@require_POST
def classroom_delete_view(request, classroom_id):
    classroom = get_object_or_404(Classroom, pk=classroom_id)

    try:
        classroom.delete()
        messages.success(request, "Classroom deleted successfully.")
    except ProtectedError:
        messages.error(
            request,
            "This classroom cannot be deleted because subjects or student records are linked to it. Deactivate it instead.",
        )

    return redirect("academics:overview")



@admin_required
@require_POST
def subject_delete_view(request, subject_id):
    subject = get_object_or_404(Subject, pk=subject_id)

    try:
        with transaction.atomic():
            # Attendance sessions belonging to this subject
            sessions = AttendanceSession.objects.filter(subject=subject)

            # Never delete a subject if any attendance record exists.
            has_attendance = AttendanceRecord.objects.filter(
                session__subject=subject
            ).exists()

            if has_attendance:
                messages.error(
                    request,
                    "This subject has attendance records. Permanent deletion "
                    "is blocked to protect attendance history. Deactivate it instead."
                )
                return redirect("academics:overview")

            # Delete empty attendance sessions first.
            sessions.delete()

            # Delete linked faculty assignments.
            FacultyAssignment.objects.filter(subject=subject).delete()

            # Delete linked student enrolments.
            StudentEnrolment.objects.filter(subject=subject).delete()

            # Finally delete the subject.
            subject.delete()

        messages.success(
            request,
            f"Subject '{subject.code}' and its unused linked records were permanently deleted."
        )

    except ProtectedError:
        messages.error(
            request,
            "This subject still has protected linked records and cannot be deleted."
        )

    return redirect("academics:overview")


@admin_required
def assignment_list_view(request):
    if request.method == "POST":
        form = FacultyAssignmentForm(request.POST)
        if form.is_valid():
            try:
                form.save()
                messages.success(request, "Faculty assignment saved.")
                return redirect("academics:assignments")
            except IntegrityError:
                messages.error(request, "This faculty member is already assigned to that subject.")
    else:
        form = FacultyAssignmentForm()

    assignments = FacultyAssignment.objects.select_related(
        "faculty__user",
        "subject",
        "subject__classroom",
    ).all()
    return render(
        request,
        "academics/assignments.html",
        {"assignments": assignments, "form": form},
    )


@admin_required
@require_POST
def assignment_toggle_view(request, assignment_id: int):
    assignment = get_object_or_404(FacultyAssignment, pk=assignment_id)
    assignment.is_active = not assignment.is_active
    assignment.save(update_fields=["is_active"])
    state = "activated" if assignment.is_active else "deactivated"
    messages.success(request, f"Assignment {assignment.faculty.faculty_code} -> {assignment.subject.code} {state}.")
    return redirect("academics:assignments")


@admin_required
def enrolment_list_view(request):
    subject_filter = request.GET.get("subject", "").strip()
    single_form = StudentEnrolmentForm()
    bulk_form = BulkClassroomEnrolmentForm()

    if request.method == "POST":
        action = request.POST.get("action", "single")
        if action == "bulk":
            bulk_form = BulkClassroomEnrolmentForm(request.POST)
            if bulk_form.is_valid():
                classroom = bulk_form.cleaned_data["classroom"]
                subject = bulk_form.cleaned_data["subject"]
                students = StudentProfile.objects.filter(classroom=classroom, user__is_active=True)
                created_count = 0
                reactivated_count = 0
                with transaction.atomic():
                    for student in students:
                        obj, created = StudentEnrolment.objects.get_or_create(
                            student=student,
                            subject=subject,
                            defaults={"is_active": True},
                        )
                        if created:
                            created_count += 1
                        elif not obj.is_active:
                            obj.is_active = True
                            obj.save(update_fields=["is_active"])
                            reactivated_count += 1
                messages.success(
                    request,
                    f"Bulk enrolment complete for {subject.code}: {created_count} new, {reactivated_count} reactivated.",
                )
                return redirect("academics:enrolments")
        else:
            single_form = StudentEnrolmentForm(request.POST)
            if single_form.is_valid():
                try:
                    single_form.save()
                    messages.success(request, "Student enrolment created.")
                    return redirect("academics:enrolments")
                except IntegrityError:
                    messages.error(request, "This student is already enrolled in the selected subject.")

    enrolments = StudentEnrolment.objects.select_related(
        "student__user",
        "student__classroom",
        "subject",
        "subject__classroom",
    ).all()
    if subject_filter.isdigit():
        enrolments = enrolments.filter(subject_id=int(subject_filter))

    subjects = Subject.objects.select_related("classroom").all()
    return render(
        request,
        "academics/enrolments.html",
        {
            "enrolments": enrolments,
            "single_form": single_form,
            "bulk_form": bulk_form,
            "subjects": subjects,
            "subject_filter": subject_filter,
        },
    )


@admin_required
@require_POST
def enrolment_toggle_view(request, enrolment_id: int):
    enrolment = get_object_or_404(StudentEnrolment, pk=enrolment_id)
    enrolment.is_active = not enrolment.is_active
    enrolment.save(update_fields=["is_active"])
    state = "activated" if enrolment.is_active else "deactivated"
    messages.success(
        request,
        f"Enrolment {enrolment.student.student_number} -> {enrolment.subject.code} {state}.",
    )
    return redirect("academics:enrolments")
@faculty_required
def faculty_subjects_view(request):
    """Show active subjects and this faculty member's assignment status."""

    faculty_profile = getattr(request.user, "faculty_profile", None)

    if faculty_profile is None:
        messages.error(request, "Faculty profile not found.")
        return redirect("core:dashboard")

    active_assignment = FacultyAssignment.objects.filter(
        faculty=faculty_profile,
        subject=OuterRef("pk"),
        is_active=True,
    )

    subjects = (
        Subject.objects.filter(is_active=True, classroom__is_active=True)
        .select_related("classroom", "classroom__semester")
        .annotate(is_enrolled=Exists(active_assignment))
    )

    return render(
        request,
        "academics/faculty_subjects.html",
        {
            "subjects": subjects,
            "faculty_profile": faculty_profile,
        },
    )


@faculty_required
@require_POST
def faculty_subject_enrol_view(request, subject_id):
    """Allow a faculty member to enrol only themselves in an active subject."""

    faculty_profile = getattr(request.user, "faculty_profile", None)

    if faculty_profile is None:
        messages.error(request, "Faculty profile not found.")
        return redirect("core:dashboard")

    subject = get_object_or_404(
        Subject,
        pk=subject_id,
        is_active=True,
        classroom__is_active=True,
    )

    assignment, created = FacultyAssignment.objects.get_or_create(
        faculty=faculty_profile,
        subject=subject,
        defaults={"is_active": True},
    )

    if created:
        messages.success(
            request,
            f"You have successfully enrolled in {subject.code} - {subject.name}.",
        )
    elif not assignment.is_active:
        assignment.is_active = True
        assignment.save(update_fields=["is_active"])
        messages.success(
            request,
            f"Your previous assignment for {subject.code} has been reactivated.",
        )
    else:
        messages.info(
            request,
            f"You are already enrolled in {subject.code} - {subject.name}.",
        )

    return redirect("academics:faculty_subjects")
@faculty_required
def faculty_subject_students_view(request, subject_id):
    """Show enrolled students for the logged-in faculty's assigned subject."""

    faculty_profile = getattr(request.user, "faculty_profile", None)

    if faculty_profile is None:
        messages.error(request, "Faculty profile not found.")
        return redirect("core:dashboard")

    # Verify that this subject is assigned to the logged-in faculty.
    subject = get_object_or_404(
        Subject,
        pk=subject_id,
        is_active=True,
        faculty_assignments__faculty=faculty_profile,
        faculty_assignments__is_active=True,
    )

    # Get only active student enrolments for this subject.
    enrolments = (
        StudentEnrolment.objects.filter(
            subject=subject,
            is_active=True,
        )
        .select_related(
            "student",
            "student__user",
            "student__classroom",
        )
        .order_by("student__roll_number", "student__student_number")
    )

    return render(
        request,
        "academics/faculty_subject_students.html",
        {
            "subject": subject,
            "enrolments": enrolments,
            "total_students": enrolments.count(),
        },
    )

@faculty_required
@require_POST
def faculty_subject_student_remove_view(request, subject_id, enrolment_id):
    """Remove a student only from this faculty member's assigned subject."""

    faculty_profile = getattr(request.user, "faculty_profile", None)

    if faculty_profile is None:
        messages.error(request, "Faculty profile not found.")
        return redirect("core:dashboard")

    with transaction.atomic():
        enrolment = get_object_or_404(
            StudentEnrolment.objects.select_for_update().select_related(
                "student",
                "subject",
            ),
            pk=enrolment_id,
            subject_id=subject_id,
            subject__is_active=True,
            subject__faculty_assignments__faculty=faculty_profile,
            subject__faculty_assignments__is_active=True,
            is_active=True,
        )

        enrolment.is_active = False
        enrolment.save(update_fields=["is_active"])

        log_audit_event(
            event_type=AuditLog.EventType.USER_UPDATED,
            summary=(
                f"Student {enrolment.student.student_number} "
                f"removed from subject {enrolment.subject.code} by faculty."
            ),
            actor=request.user,
            related_object_type="StudentEnrolment",
            related_object_id=enrolment.id,
            details={
                "action": "REMOVED_FROM_SUBJECT",
                "student_number": enrolment.student.student_number,
                "subject_code": enrolment.subject.code,
            },
            request=request,
        )

    messages.success(
        request,
        f"Student {enrolment.student.student_number} removed from {enrolment.subject.code}.",
    )

    return redirect(
        "academics:faculty_subject_students",
        subject_id=subject_id,
    )
@faculty_required
def faculty_pending_students_view(request):
    """Show pending students from this faculty's assigned classrooms."""

    faculty_profile = getattr(request.user, "faculty_profile", None)

    if faculty_profile is None:
        messages.error(request, "Faculty profile not found.")
        return redirect("core:dashboard")

    classroom_ids = FacultyAssignment.objects.filter(
        faculty=faculty_profile,
        is_active=True,
        subject__is_active=True,
        subject__classroom__is_active=True,
    ).values_list("subject__classroom_id", flat=True).distinct()

    pending_students = (
        StudentProfile.objects.filter(
            classroom_id__in=classroom_ids,
            user__role=User.Role.STUDENT,
            is_approved=False,
        )
        .select_related("user", "classroom")
        .order_by("classroom__name", "roll_number", "student_number")
    )

    return render(
        request,
        "academics/faculty_pending_students.html",
        {
            "pending_students": pending_students,
            "total_pending": pending_students.count(),
        },
    )


@faculty_required
@require_POST
def faculty_student_approve_view(request, student_id):
    """Approve a pending student and enrol them in active classroom subjects."""

    faculty_profile = getattr(request.user, "faculty_profile", None)

    if faculty_profile is None:
        messages.error(request, "Faculty profile not found.")
        return redirect("core:dashboard")

    classroom_ids = FacultyAssignment.objects.filter(
        faculty=faculty_profile,
        is_active=True,
        subject__is_active=True,
        subject__classroom__is_active=True,
    ).values_list("subject__classroom_id", flat=True).distinct()

    with transaction.atomic():
        student = get_object_or_404(
            StudentProfile.objects.select_for_update().select_related(
                "user", "classroom"
            ),
            pk=student_id,
            classroom_id__in=classroom_ids,
            user__role=User.Role.STUDENT,
            is_approved=False,
        )

        student.is_approved = True
        student.approval_notice_pending = True

        student.save(
            update_fields=[
                "is_approved",
                "approval_notice_pending",
                "updated_at",
            ]
        )
        subjects = Subject.objects.filter(
            classroom_id=student.classroom_id,
            is_active=True,
        )
        enrolled_count = 0

        for subject in subjects:
            enrolment, created = StudentEnrolment.objects.get_or_create(
                student=student,
                subject=subject,
                defaults={"is_active": True},
            )

            if created:
                enrolled_count += 1
            elif not enrolment.is_active:
                enrolment.is_active = True
                enrolment.save(update_fields=["is_active"])
                enrolled_count += 1

        log_audit_event(
            event_type=AuditLog.EventType.USER_UPDATED,
            summary=(
                f"Student {student.student_number} approved by faculty."
            ),
            actor=request.user,
            related_object_type="StudentProfile",
            related_object_id=student.id,
            details={
                "action": "STUDENT_APPROVED",
                "student_number": student.student_number,
                "enrolled_subjects": enrolled_count,
            },
            request=request,
        )

    if enrolled_count:
        messages.success(
            request,
            f"Student {student.student_number} approved and enrolled in "
            f"{enrolled_count} subject(s).",
        )
    else:
        messages.warning(
            request,
            f"Student {student.student_number} approved, but no active subjects "
            "were found in the classroom.",
        )

    return redirect("academics:faculty_pending_students")
