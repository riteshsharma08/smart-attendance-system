import csv
from datetime import datetime, timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Count, Q
from django.db import transaction
from django.db.models.deletion import ProtectedError
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from academics.models import Classroom, StudentEnrolment, Subject
from accounts.decorators import admin_required, faculty_or_admin_required, faculty_required, student_required
from accounts.models import StudentProfile
from attendance.forms import (
    AttendanceCorrectionForm,
    AttendanceSessionCreateForm,
    SystemSettingForm,
)
from attendance.models import AttendanceRecord, AttendanceSession, SystemSetting
from attendance.services import (
    build_scan_url,
    calculate_student_subject_stats,
    cancel_attendance_session,
    close_attendance_session,
    correct_attendance_record,
    create_attendance_session,
    faculty_is_assigned_to_subject,
    generate_qr_data_uri,
    get_or_rotate_active_token,
    preview_qr_scan,
    submit_qr_attendance,
)
from audit.models import AuditLog
from audit.services import log_audit_event
from core.utils import sanitize_csv_cell


def _assert_session_access(user, session: AttendanceSession):
    if user.is_admin_role:
        return
    if user.is_faculty_role and hasattr(user, "faculty_profile"):
        fp = user.faculty_profile
        if session.faculty_id == fp.id or faculty_is_assigned_to_subject(fp, session.subject):
            return
    raise PermissionDenied("You do not have permission to access this attendance session.")


@admin_required
def clear_old_sessions_view(request):
    now = timezone.now()
    cutoff_date = now - timedelta(days=30)

    # Only old, closed/cancelled/expired sessions without attendance records.
    eligible_sessions = AttendanceSession.objects.filter(
        start_time__lt=cutoff_date,
        records__isnull=True,
    ).filter(
        Q(status__in=[
            AttendanceSession.Status.CLOSED,
            AttendanceSession.Status.CANCELLED,
        ])
        | Q(
            status=AttendanceSession.Status.OPEN,
            expiry_time__lt=now,
        )
    )

    if request.method == "POST":
        with transaction.atomic():
            # Recheck eligibility at the time of deletion.
            sessions_to_delete = AttendanceSession.objects.filter(
                start_time__lt=cutoff_date,
                records__isnull=True,
            ).filter(
                Q(status__in=[
                    AttendanceSession.Status.CLOSED,
                    AttendanceSession.Status.CANCELLED,
                ])
                | Q(
                    status=AttendanceSession.Status.OPEN,
                    expiry_time__lt=now,
                )
            )

            deleted_count = sessions_to_delete.count()
            sessions_to_delete.delete()

            log_audit_event(
                event_type=AuditLog.EventType.SESSION_CLEANUP,
                summary=f"Admin cleaned up {deleted_count} old attendance sessions",
                actor=request.user,
                related_object_type="AttendanceSession",
                details={
                    "deleted_sessions": deleted_count,
                    "retention_days": 30,
                    "attendance_records_preserved": True,
                },
                request=request,
            )

        messages.success(
            request,
            f"Cleanup completed. {deleted_count} old attendance session(s) deleted. Attendance records were preserved.",
        )
        return redirect("attendance:session_list")

    return render(
        request,
        "attendance/clear_old_sessions.html",
        {
            "eligible_count": eligible_sessions.count(),
            "cutoff_date": cutoff_date,
        },
    )

@admin_required
@require_POST
def clean_out_all_sessions_view(request):
    try:
        with transaction.atomic():
            sessions = AttendanceSession.objects.all()

            session_count = sessions.count()

            # Count attendance records before deletion.
            record_count = AttendanceRecord.objects.filter(
                session__in=sessions
            ).count()

            # Delete attendance records first because session FK uses PROTECT.
            AttendanceRecord.objects.filter(
                session__in=sessions
            ).delete()

            # Now delete all attendance sessions.
            sessions.delete()

            # Keep audit logs as a record of the cleanup action.
            log_audit_event(
                event_type=AuditLog.EventType.SESSION_CLEANUP,
                summary=(
                    f"Admin permanently deleted {session_count} "
                    f"sessions and {record_count} attendance records."
                ),
                actor=request.user,
                related_object_type="AttendanceSession",
                details={
                    "deleted_sessions": session_count,
                    "deleted_attendance_records": record_count,
                    "permanent_cleanup": True,
                    "audit_logs_preserved": True,
                },
                request=request,
            )

        messages.success(
            request,
            f"Permanent cleanup completed: {session_count} session(s) "
            f"and {record_count} attendance record(s) deleted."
        )

    except ProtectedError:
        messages.error(
            request,
            "Cleanup blocked because some sessions have other protected linked records. "
            "No data was deleted."
        )

    return redirect("attendance:session_list")


@faculty_or_admin_required
def session_list_view(request):
    user = request.user
    sessions = AttendanceSession.objects.select_related(
        "subject",
        "subject__classroom",
        "faculty__user",
    ).annotate(
        present_count=Count("records", filter=Q(records__status=AttendanceRecord.Status.PRESENT)),
    )
    if not user.is_admin_role:
        fp = getattr(user, "faculty_profile", None)
        if fp is None:
            raise PermissionDenied("Faculty profile is required.")
        sessions = sessions.filter(
            Q(faculty=fp) | Q(subject__faculty_assignments__faculty=fp, subject__faculty_assignments__is_active=True)
        ).distinct()

    subject_id = request.GET.get("subject", "").strip()
    status_filter = request.GET.get("status", "").strip()
    if subject_id.isdigit():
        sessions = sessions.filter(subject_id=int(subject_id))
    if status_filter in AttendanceSession.Status.values:
        sessions = sessions.filter(status=status_filter)

    if user.is_admin_role:
        available_subjects = Subject.objects.filter(is_active=True)
    else:
        available_subjects = Subject.objects.filter(
            faculty_assignments__faculty=user.faculty_profile,
            faculty_assignments__is_active=True,
            is_active=True,
        ).distinct()

    return render(
        request,
        "attendance/session_list.html",
        {
            "sessions": sessions,
            "available_subjects": available_subjects,
            "selected_subject": subject_id,
            "selected_status": status_filter,
            "status_choices": AttendanceSession.Status.choices,
        },
    )


@faculty_required
def session_create_view(request):
    faculty_profile = getattr(request.user, "faculty_profile", None)
    if faculty_profile is None:
        raise PermissionDenied("Faculty profile is required to start attendance sessions.")

    assigned_subjects = Subject.objects.filter(
        faculty_assignments__faculty=faculty_profile,
        faculty_assignments__is_active=True,
        is_active=True,
    ).select_related("classroom").distinct()

    sys_setting = SystemSetting.get_solo()
    now_local = timezone.localtime(timezone.now()).replace(second=0, microsecond=0)
    default_expiry = now_local + timedelta(minutes=sys_setting.default_session_duration_minutes)

    if request.method == "POST":
        form = AttendanceSessionCreateForm(request.POST, assigned_subjects_qs=assigned_subjects)
        if form.is_valid():
            data = form.cleaned_data
            try:
                session = create_attendance_session(
                    faculty_profile=faculty_profile,
                    subject=data["subject"],
                    start_time=data["start_time"],
                    expiry_time=data["expiry_time"],
                    title=data["title"],
                    rotation_interval_seconds=data["rotation_interval_seconds"],
                    actor=request.user,
                    request=request,
                )
                messages.success(request, f"Attendance session started for {session.subject.code}.")
                return redirect("attendance:session_detail", session_id=session.id)
            except (PermissionDenied, ValidationError) as exc:
                messages.error(request, str(exc))
    else:
        initial_subject = request.GET.get("subject")
        form = AttendanceSessionCreateForm(
            assigned_subjects_qs=assigned_subjects,
            initial={
                "subject": initial_subject if initial_subject and initial_subject.isdigit() else None,
                "start_time": now_local.strftime("%Y-%m-%dT%H:%M"),
                "expiry_time": default_expiry.strftime("%Y-%m-%dT%H:%M"),
                "rotation_interval_seconds": sys_setting.default_qr_rotation_seconds,
            },
        )

    return render(
        request,
        "attendance/session_create.html",
        {
            "form": form,
            "has_assigned_subjects": assigned_subjects.exists(),
        },
    )


@faculty_or_admin_required
def session_detail_view(request, session_id: int):
    session = get_object_or_404(
        AttendanceSession.objects.select_related("subject", "subject__classroom", "faculty__user"),
        pk=session_id,
    )
    _assert_session_access(request.user, session)

    session, raw_token, _ = get_or_rotate_active_token(session, actor=request.user, request=request)
    qr_data_uri = None
    scan_url = None
    if raw_token is not None:
        scan_url = build_scan_url(request, session, raw_token)
        qr_data_uri = generate_qr_data_uri(scan_url)

    enrolments = (
        StudentEnrolment.objects.filter(subject=session.subject, is_active=True)
        .select_related("student__user")
        .order_by("student__roll_number", "student__student_number")
    )
    records_by_student = {
        rec.student_id: rec
        for rec in AttendanceRecord.objects.filter(session=session).select_related(
            "student__user", "last_corrected_by"
        )
    }

    roster = []
    present_count = 0
    excused_count = 0
    absent_count = 0
    unmarked_count = 0

    for enrolment in enrolments:
        rec = records_by_student.pop(enrolment.student_id, None)
        if rec is None:
            unmarked_count += 1
        elif rec.status == AttendanceRecord.Status.PRESENT:
            present_count += 1
        elif rec.status == AttendanceRecord.Status.EXCUSED:
            excused_count += 1
        else:
            absent_count += 1
        roster.append({"student": enrolment.student, "record": rec, "is_enrolled": True})

    # Include any extra records (e.g., formerly enrolled students)
    for extra_rec in records_by_student.values():
        roster.append({"student": extra_rec.student, "record": extra_rec, "is_enrolled": False})

    now = timezone.now()
    seconds_until_expiry = max(int((session.expiry_time - now).total_seconds()), 0) if session.status == AttendanceSession.Status.OPEN else 0
    seconds_until_rotation = 0
    if session.is_currently_open(now) and session.rotation_interval_seconds > 0:
        elapsed = (now - session.token_rotated_at).total_seconds()
        seconds_until_rotation = max(int(session.rotation_interval_seconds - elapsed), 0)

    return render(
        request,
        "attendance/session_detail.html",
        {
            "session": session,
            "qr_data_uri": qr_data_uri,
            "scan_url": scan_url,
            "roster": roster,
            "enrolled_count": enrolments.count(),
            "present_count": present_count,
            "excused_count": excused_count,
            "absent_count": absent_count,
            "unmarked_count": unmarked_count,
            "seconds_until_expiry": seconds_until_expiry,
            "seconds_until_rotation": seconds_until_rotation,
            "status_choices": AttendanceRecord.Status.choices,
        },
    )


@faculty_or_admin_required
def session_qr_status_json(request, session_id: int):
    session = get_object_or_404(AttendanceSession, pk=session_id)
    _assert_session_access(request.user, session)

    session, raw_token, rotated = get_or_rotate_active_token(session, actor=request.user, request=request)
    qr_data_uri = None
    scan_url = None
    if raw_token is not None:
        scan_url = build_scan_url(request, session, raw_token)
        qr_data_uri = generate_qr_data_uri(scan_url)

    now = timezone.now()
    enrolled_count = StudentEnrolment.objects.filter(subject=session.subject, is_active=True).count()
    present_count = AttendanceRecord.objects.filter(
        session=session, status=AttendanceRecord.Status.PRESENT
    ).count()
    recent_records = [
        {
            "student_number": rec.student.student_number,
            "name": rec.student.user.display_name,
            "status": rec.get_status_display(),
            "source": rec.get_source_display(),
            "marked_at": timezone.localtime(rec.marked_at).strftime("%H:%M:%S"),
        }
        for rec in AttendanceRecord.objects.filter(session=session)
        .select_related("student__user")
        .order_by("-marked_at")[:15]
    ]

    seconds_until_expiry = max(int((session.expiry_time - now).total_seconds()), 0) if session.status == AttendanceSession.Status.OPEN else 0
    seconds_until_rotation = 0
    if session.is_currently_open(now) and session.rotation_interval_seconds > 0:
        elapsed = (now - session.token_rotated_at).total_seconds()
        seconds_until_rotation = max(int(session.rotation_interval_seconds - elapsed), 0)

    return JsonResponse(
        {
            "status": session.status,
            "effective_status": session.effective_status,
            "effective_status_label": session.effective_status_label,
            "is_open": session.is_currently_open(now),
            "rotated": rotated,
            "qr_data_uri": qr_data_uri,
            "scan_url": scan_url,
            "present_count": present_count,
            "enrolled_count": enrolled_count,
            "seconds_until_expiry": seconds_until_expiry,
            "seconds_until_rotation": seconds_until_rotation,
            "recent_records": recent_records,
        }
    )


@faculty_or_admin_required
@require_POST
def session_rotate_qr_view(request, session_id: int):
    session = get_object_or_404(AttendanceSession, pk=session_id)
    _assert_session_access(request.user, session)
    _, raw_token, rotated = get_or_rotate_active_token(session, force=True, actor=request.user, request=request)
    if rotated and raw_token is not None:
        messages.success(request, "QR token rotated. Previous QR codes are now invalid.")
    else:
        messages.warning(request, "QR token cannot be rotated because the session is no longer open.")
    return redirect("attendance:session_detail", session_id=session.id)


@faculty_or_admin_required
@require_POST
def session_close_view(request, session_id: int):
    session = get_object_or_404(AttendanceSession, pk=session_id)
    _assert_session_access(request.user, session)
    try:
        close_attendance_session(session, actor=request.user, request=request)
        messages.success(request, "Attendance session closed successfully.")
    except (PermissionDenied, ValidationError) as exc:
        messages.error(request, str(exc))
    return redirect("attendance:session_detail", session_id=session.id)


@faculty_or_admin_required
@require_POST
def session_cancel_view(request, session_id: int):
    session = get_object_or_404(AttendanceSession, pk=session_id)
    _assert_session_access(request.user, session)
    try:
        cancel_attendance_session(session, actor=request.user, request=request)
        messages.warning(request, "Attendance session has been cancelled and excluded from percentage calculations.")
    except (PermissionDenied, ValidationError) as exc:
        messages.error(request, str(exc))
    return redirect("attendance:session_detail", session_id=session.id)


@faculty_or_admin_required
@require_POST
def correct_attendance_view(request, session_id: int):
    session = get_object_or_404(AttendanceSession, pk=session_id)
    _assert_session_access(request.user, session)
    form = AttendanceCorrectionForm(request.POST)
    if not form.is_valid():
        for field_errors in form.errors.values():
            for err in field_errors:
                messages.error(request, err)
        return redirect("attendance:session_detail", session_id=session.id)

    student = get_object_or_404(StudentProfile, pk=form.cleaned_data["student_id"])
    try:
        correct_attendance_record(
            session=session,
            student=student,
            new_status=form.cleaned_data["status"],
            reason=form.cleaned_data["reason"],
            actor=request.user,
            request=request,
        )
        messages.success(request, f"Updated attendance for {student.student_number} and recorded audit log.")
    except (PermissionDenied, ValidationError) as exc:
        messages.error(request, str(exc))
    return redirect("attendance:session_detail", session_id=session.id)


@login_required
def scan_qr_view(request):
    """
    Student QR scan landing page & in-app camera scanner.
    If unauthenticated, Django's @login_required redirects to login preserving ?next=...
    so after login the student returns here and the session/token are freshly validated.
    """
    session_param = request.GET.get("session", "").strip()
    token_param = request.GET.get("token", "").strip()

    if not session_param and not token_param:
        return render(request, "attendance/scan_camera.html")

    preview = preview_qr_scan(
        user=request.user,
        session_public_id=session_param,
        submitted_token=token_param,
    )
    return render(
        request,
        "attendance/scan_confirm.html",
        {
            "preview": preview,
            "session_param": session_param,
            "token_param": token_param,
        },
    )


@login_required
@require_POST
def submit_attendance_view(request):
    session_param = request.POST.get("session", "").strip()
    token_param = request.POST.get("token", "").strip()
    result = submit_qr_attendance(
        user=request.user,
        session_public_id=session_param,
        submitted_token=token_param,
        request=request,
    )
    return render(
        request,
        "attendance/scan_result.html",
        {"result": result},
    )


@student_required
def student_history_view(request):
    student_profile = getattr(request.user, "student_profile", None)
    if student_profile is None:
        raise PermissionDenied("Student profile not found.")

    subject_id = request.GET.get("subject", "").strip()
    date_from_str = request.GET.get("date_from", "").strip()
    date_to_str = request.GET.get("date_to", "").strip()

    date_from = None
    date_to = None
    try:
        if date_from_str:
            date_from = datetime.strptime(date_from_str, "%Y-%m-%d").date()
        if date_to_str:
            date_to = datetime.strptime(date_to_str, "%Y-%m-%d").date()
    except ValueError:
        messages.error(request, "Invalid date format. Please use YYYY-MM-DD.")

    enrolments = StudentEnrolment.objects.filter(
        student=student_profile,
        is_active=True,
    ).select_related("subject", "subject__classroom")

    threshold = SystemSetting.get_solo().low_attendance_threshold_percent
    subject_summaries = [
        calculate_student_subject_stats(
            student=student_profile,
            subject=enr.subject,
            date_from=date_from,
            date_to=date_to,
            threshold_percent=threshold,
        )
        for enr in enrolments
    ]

    records_qs = AttendanceRecord.objects.filter(student=student_profile).select_related(
        "session",
        "session__subject",
        "session__faculty__user",
    ).order_by("-session__start_time", "-marked_at")

    if subject_id.isdigit():
        records_qs = records_qs.filter(session__subject_id=int(subject_id))
    if date_from is not None:
        records_qs = records_qs.filter(session__start_time__date__gte=date_from)
    if date_to is not None:
        records_qs = records_qs.filter(session__start_time__date__lte=date_to)

    return render(
        request,
        "attendance/student_history.html",
        {
            "student_profile": student_profile,
            "subject_summaries": subject_summaries,
            "records": records_qs,
            "enrolments": enrolments,
            "selected_subject": subject_id,
            "date_from": date_from_str,
            "date_to": date_to_str,
            "threshold": threshold,
        },
    )


def _get_permitted_report_queryset(request):
    """Shared role-scoped filtering for attendance reports and CSV exports."""
    user = request.user
    if user.is_admin_role:
        permitted_subjects = Subject.objects.select_related("classroom").all()
    elif user.is_faculty_role and hasattr(user, "faculty_profile"):
        permitted_subjects = Subject.objects.select_related("classroom").filter(
            faculty_assignments__faculty=user.faculty_profile,
            faculty_assignments__is_active=True,
        ).distinct()
    else:
        raise PermissionDenied("Only authorised faculty or administrators can access attendance reports.")

    subject_id = request.GET.get("subject", "").strip()
    classroom_id = request.GET.get("classroom", "").strip()
    student_query = request.GET.get("student", "").strip()
    date_single_str = request.GET.get("date", "").strip()
    date_from_str = request.GET.get("date_from", "").strip()
    date_to_str = request.GET.get("date_to", "").strip()

    if subject_id.isdigit():
        if not permitted_subjects.filter(pk=int(subject_id)).exists():
            raise PermissionDenied("You are not assigned to the requested subject.")
        filtered_subjects = permitted_subjects.filter(pk=int(subject_id))
    else:
        filtered_subjects = permitted_subjects

    if classroom_id.isdigit():
        filtered_subjects = filtered_subjects.filter(classroom_id=int(classroom_id))

    date_single = None
    date_from = None
    date_to = None
    try:
        if date_single_str:
            date_single = datetime.strptime(date_single_str, "%Y-%m-%d").date()
        if date_from_str:
            date_from = datetime.strptime(date_from_str, "%Y-%m-%d").date()
        if date_to_str:
            date_to = datetime.strptime(date_to_str, "%Y-%m-%d").date()
    except ValueError:
        messages.error(request, "Invalid date filter provided. Use YYYY-MM-DD.")

    records_qs = AttendanceRecord.objects.filter(
        session__subject__in=filtered_subjects
    ).select_related(
        "session",
        "session__subject",
        "session__subject__classroom",
        "student",
        "student__user",
    ).order_by("-session__start_time", "student__student_number")

    if student_query:
        records_qs = records_qs.filter(
            Q(student__student_number__icontains=student_query)
            | Q(student__roll_number__icontains=student_query)
            | Q(student__user__first_name__icontains=student_query)
            | Q(student__user__last_name__icontains=student_query)
            | Q(student__user__username__icontains=student_query)
        )
    if date_single is not None:
        records_qs = records_qs.filter(session__start_time__date=date_single)
    if date_from is not None:
        records_qs = records_qs.filter(session__start_time__date__gte=date_from)
    if date_to is not None:
        records_qs = records_qs.filter(session__start_time__date__lte=date_to)

    return {
        "permitted_subjects": permitted_subjects,
        "filtered_subjects": filtered_subjects,
        "records_qs": records_qs,
        "student_query": student_query,
        "subject_id": subject_id,
        "classroom_id": classroom_id,
        "date_single": date_single,
        "date_from": date_from,
        "date_to": date_to,
        "date_single_str": date_single_str,
        "date_from_str": date_from_str,
        "date_to_str": date_to_str,
    }


@faculty_or_admin_required
def attendance_report_view(request):
    ctx = _get_permitted_report_queryset(request)
    threshold = SystemSetting.get_solo().low_attendance_threshold_percent

    # Build percentage summary for enrolled students within permitted filtered subjects
    enrolments_qs = StudentEnrolment.objects.filter(
        subject__in=ctx["filtered_subjects"],
        is_active=True,
    ).select_related("student__user", "subject", "subject__classroom")

    if ctx["student_query"]:
        q = ctx["student_query"]
        enrolments_qs = enrolments_qs.filter(
            Q(student__student_number__icontains=q)
            | Q(student__roll_number__icontains=q)
            | Q(student__user__first_name__icontains=q)
            | Q(student__user__last_name__icontains=q)
            | Q(student__user__username__icontains=q)
        )

    eff_from = ctx["date_single"] or ctx["date_from"]
    eff_to = ctx["date_single"] or ctx["date_to"]

    summary_rows = []
    for enr in enrolments_qs[:200]:
        stats = calculate_student_subject_stats(
            student=enr.student,
            subject=enr.subject,
            date_from=eff_from,
            date_to=eff_to,
            threshold_percent=threshold,
        )
        summary_rows.append({"student": enr.student, **stats})

    classrooms = Classroom.objects.filter(subjects__in=ctx["permitted_subjects"]).distinct()

    return render(
        request,
        "attendance/reports.html",
        {
            "permitted_subjects": ctx["permitted_subjects"],
            "classrooms": classrooms,
            "records": ctx["records_qs"][:300],
            "summary_rows": summary_rows,
            "selected_subject": ctx["subject_id"],
            "selected_classroom": ctx["classroom_id"],
            "student_query": ctx["student_query"],
            "date_single": ctx["date_single_str"],
            "date_from": ctx["date_from_str"],
            "date_to": ctx["date_to_str"],
            "threshold": threshold,
        },
    )


@faculty_or_admin_required
def attendance_export_csv_view(request):
    ctx = _get_permitted_report_queryset(request)
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    timestamp_label = timezone.localtime(timezone.now()).strftime("%Y%m%d_%H%M%S")
    response["Content-Disposition"] = f'attachment; filename="attendance_report_{timestamp_label}.csv"'

    writer = csv.writer(response)
    writer.writerow(
        [
            "Student Number",
            "Roll Number",
            "Student Name",
            "Subject Code",
            "Subject Name",
            "Class",
            "Session Title",
            "Session Start",
            "Status",
            "Source",
            "Marked At",
            "Correction Reason",
        ]
    )
    for rec in ctx["records_qs"].iterator():
        writer.writerow(
            [
                sanitize_csv_cell(rec.student.student_number),
                sanitize_csv_cell(rec.student.roll_number),
                sanitize_csv_cell(rec.student.user.display_name),
                sanitize_csv_cell(rec.session.subject.code),
                sanitize_csv_cell(rec.session.subject.name),
                sanitize_csv_cell(rec.session.subject.classroom.name),
                sanitize_csv_cell(rec.session.title or f"{rec.session.subject.code} Session"),
                sanitize_csv_cell(timezone.localtime(rec.session.start_time).strftime("%Y-%m-%d %H:%M")),
                sanitize_csv_cell(rec.get_status_display()),
                sanitize_csv_cell(rec.get_source_display()),
                sanitize_csv_cell(timezone.localtime(rec.marked_at).strftime("%Y-%m-%d %H:%M:%S")),
                sanitize_csv_cell(rec.last_correction_reason),
            ]
        )
    return response


@admin_required
def system_settings_view(request):
    setting = SystemSetting.get_solo()
    if request.method == "POST":
        form = SystemSettingForm(request.POST, instance=setting)
        if form.is_valid():
            obj = form.save(commit=False)
            obj.updated_by = request.user
            obj.save()
            log_audit_event(
                event_type=AuditLog.EventType.SYSTEM_SETTINGS_UPDATED,
                summary="Updated global attendance system settings",
                actor=request.user,
                related_object_type="SystemSetting",
                related_object_id=obj.id,
                details={
                    "default_session_duration_minutes": obj.default_session_duration_minutes,
                    "default_qr_rotation_seconds": obj.default_qr_rotation_seconds,
                    "low_attendance_threshold_percent": str(obj.low_attendance_threshold_percent),
                },
                request=request,
            )
            messages.success(request, "System settings updated.")
            return redirect("attendance:system_settings")
    else:
        form = SystemSettingForm(instance=setting)
    return render(request, "attendance/system_settings.html", {"form": form, "setting": setting})
