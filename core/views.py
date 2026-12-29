from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.shortcuts import redirect, render
from django.utils import timezone

from academics.models import Classroom, FacultyAssignment, StudentEnrolment, Subject
from accounts.models import User
from attendance.models import AttendanceRecord, AttendanceSession, SystemSetting
from attendance.services import calculate_student_subject_stats
from audit.models import AuditLog


def home_view(request):
    if request.user.is_authenticated:
        return redirect("core:dashboard")
    from accounts.views import CustomLoginView

    return CustomLoginView.as_view()(request)


@login_required
def dashboard_view(request):
    user: User = request.user
    now = timezone.now()

    if user.is_admin_role:
        sys_setting = SystemSetting.get_solo()
        open_sessions = (
            AttendanceSession.objects.filter(
                status=AttendanceSession.Status.OPEN,
                expiry_time__gt=now,
            )
            .select_related("subject", "faculty__user")
            .annotate(present_count=Count("records", filter=Q(records__status=AttendanceRecord.Status.PRESENT)))
        )
        recent_audit_logs = AuditLog.objects.select_related("actor").all()[:10]
        rejected_today = AuditLog.objects.filter(
            created_at__date=timezone.localdate(),
            event_type__startswith="ATTENDANCE_REJECTED_",
        ).count()
        accepted_today = AttendanceRecord.objects.filter(
            marked_at__date=timezone.localdate(),
            status=AttendanceRecord.Status.PRESENT,
        ).count()
        return render(
            request,
            "core/dashboard_admin.html",
            {
                "stats": {
                    "total_users": User.objects.count(),
                    "active_students": User.objects.filter(role=User.Role.STUDENT, is_active=True).count(),
                    "active_faculty": User.objects.filter(role=User.Role.FACULTY, is_active=True).count(),
                    "classrooms": Classroom.objects.filter(is_active=True).count(),
                    "subjects": Subject.objects.filter(is_active=True).count(),
                    "open_sessions": open_sessions.count(),
                    "accepted_today": accepted_today,
                    "rejected_today": rejected_today,
                },
                "open_sessions": open_sessions,
                "recent_audit_logs": recent_audit_logs,
                "sys_setting": sys_setting,
            },
        )

    if user.is_faculty_role:
        faculty_profile = getattr(user, "faculty_profile", None)
        assigned_subjects = []
        active_sessions = []
        recent_sessions = []
        if faculty_profile is not None:
            assigned_subjects = list(
                Subject.objects.filter(
                    faculty_assignments__faculty=faculty_profile,
                    faculty_assignments__is_active=True,
                    is_active=True,
                )
                .select_related("classroom", "classroom__semester")
                .annotate(enrolled_total=Count("enrolments", filter=Q(enrolments__is_active=True), distinct=True))
                .distinct()
            )
            active_sessions = list(
                AttendanceSession.objects.filter(
                    faculty=faculty_profile,
                    status=AttendanceSession.Status.OPEN,
                    expiry_time__gt=now,
                )
                .select_related("subject", "subject__classroom")
                .annotate(present_count=Count("records", filter=Q(records__status=AttendanceRecord.Status.PRESENT)))
            )
            recent_sessions = list(
                AttendanceSession.objects.filter(faculty=faculty_profile)
                .select_related("subject", "subject__classroom")
                .annotate(present_count=Count("records", filter=Q(records__status=AttendanceRecord.Status.PRESENT)))
                .order_by("-start_time")[:8]
            )
        return render(
            request,
            "core/dashboard_faculty.html",
            {
                "faculty_profile": faculty_profile,
                "assigned_subjects": assigned_subjects,
                "active_sessions": active_sessions,
                "recent_sessions": recent_sessions,
            },
        )

    # Student dashboard
    student_profile = getattr(user, "student_profile", None)

    approval_notice = False

    if student_profile and student_profile.approval_notice_pending:
        approval_notice = True
        student_profile.approval_notice_pending = False
        student_profile.save(update_fields=["approval_notice_pending"])

    threshold = SystemSetting.get_solo().low_attendance_threshold_percent
    subject_summaries = []
    recent_records = []
    overall_present = 0
    overall_effective = 0

    if student_profile is not None:
        enrolments = StudentEnrolment.objects.filter(
            student=student_profile,
            is_active=True,
        ).select_related("subject", "subject__classroom")

        for enr in enrolments:
            stats = calculate_student_subject_stats(
                student=student_profile,
                subject=enr.subject,
                threshold_percent=threshold,
            )
            subject_summaries.append(stats)
            overall_present += stats["present_count"]
            overall_effective += stats["effective_total"]

        recent_records = list(
            AttendanceRecord.objects.filter(student=student_profile)
            .select_related("session", "session__subject")
            .order_by("-marked_at")[:10]
        )

    overall_percentage = (
        round((overall_present / overall_effective) * 100, 2)
        if overall_effective > 0 else 0.0
    )

    return render(
        request,
        "core/dashboard_student.html",
        {
            "student_profile": student_profile,
            "approval_notice": approval_notice,
            "subject_summaries": subject_summaries,
            "recent_records": recent_records,
            "overall_percentage": overall_percentage,
            "overall_present": overall_present,
            "overall_effective": overall_effective,
            "threshold": threshold,
        },
    )

def manual_fallback_guide_view(request):
    """Documented manual fallback instructions accessible to authenticated staff."""
    return render(request, "core/manual_fallback.html")
