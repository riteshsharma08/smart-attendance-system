from datetime import date, timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from academics.models import (
    AcademicYear,
    Classroom,
    FacultyAssignment,
    Semester,
    StudentEnrolment,
    Subject,
)
from accounts.models import FacultyProfile, StudentProfile, User
from attendance.models import AttendanceRecord, AttendanceSession, SystemSetting
from attendance.services import create_attendance_session
from audit.models import AuditLog
from audit.services import log_audit_event


class Command(BaseCommand):
    help = "Create development-only demo users, academic structure, enrolments, and sample attendance sessions."

    def add_arguments(self, parser):
        parser.add_argument(
            "--force",
            action="store_true",
            help="Allow running even when DJANGO_DEBUG=False (not recommended for production).",
        )

    def handle(self, *args, **options):
        if not settings.DEBUG and not options["force"]:
            raise CommandError(
                "Refusing to seed demo data when DJANGO_DEBUG=False. Pass --force only in non-production testing."
            )

        with transaction.atomic():
            sys_setting = SystemSetting.get_solo()
            sys_setting.default_session_duration_minutes = 15
            sys_setting.default_qr_rotation_seconds = 60
            sys_setting.low_attendance_threshold_percent = 75.00
            sys_setting.save()

            year, _ = AcademicYear.objects.get_or_create(
                name="2026-2027",
                defaults={
                    "start_date": date(2026, 7, 1),
                    "end_date": date(2027, 5, 31),
                    "is_active": True,
                },
            )
            sem5, _ = Semester.objects.get_or_create(
                academic_year=year,
                name="Semester V",
                defaults={"number": 5, "is_active": True},
            )
            bca_class, _ = Classroom.objects.get_or_create(
                name="BCA Third Year - Section A",
                academic_year=year,
                semester=sem5,
                defaults={"is_active": True},
            )

            # Admin account
            admin_user, created = User.objects.get_or_create(
                username="admin",
                defaults={
                    "first_name": "System",
                    "last_name": "Administrator",
                    "email": "admin@college.example.edu",
                    "role": User.Role.ADMIN,
                    "is_staff": True,
                    "is_superuser": True,
                    "is_active": True,
                },
            )
            if created:
                admin_user.set_password("AdminPass123!")
                admin_user.save()

            # Faculty accounts
            faculty_specs = [
                ("faculty1", "Dr. Anita", "Verma", "FAC-101", "Computer Applications"),
                ("faculty2", "Prof. Rajesh", "Kulkarni", "FAC-102", "Computer Applications"),
            ]
            faculty_profiles = {}
            for uname, fname, lname, fcode, dept in faculty_specs:
                fuser, fcreated = User.objects.get_or_create(
                    username=uname,
                    defaults={
                        "first_name": fname,
                        "last_name": lname,
                        "email": f"{uname}@college.example.edu",
                        "role": User.Role.FACULTY,
                        "is_active": True,
                    },
                )
                if fcreated:
                    fuser.set_password("FacultyPass123!")
                    fuser.save()
                fprof, _ = FacultyProfile.objects.get_or_create(
                    user=fuser,
                    defaults={"faculty_code": fcode, "department": dept, "phone": "9000000101"},
                )
                faculty_profiles[uname] = fprof

            # Student accounts
            student_specs = [
                ("student1", "Ritesh", "Sharma", "BCA2026001", "01"),
                ("student2", "Priya", "Nair", "BCA2026002", "02"),
                ("student3", "Aman", "Patel", "BCA2026003", "03"),
                ("student4", "Neha", "Deshmukh", "BCA2026004", "04"),
            ]
            student_profiles = {}
            for uname, fname, lname, snum, rnum in student_specs:
                suser, screated = User.objects.get_or_create(
                    username=uname,
                    defaults={
                        "first_name": fname,
                        "last_name": lname,
                        "email": f"{uname}@college.example.edu",
                        "role": User.Role.STUDENT,
                        "is_active": True,
                    },
                )
                if screated:
                    suser.set_password("StudentPass123!")
                    suser.save()
                sprof, _ = StudentProfile.objects.get_or_create(
                    user=suser,
                    defaults={
                        "student_number": snum,
                        "roll_number": rnum,
                        "classroom": bca_class,
                        "phone": "9000000201",
                    },
                )
                student_profiles[uname] = sprof

            # Subjects
            sub_dbms, _ = Subject.objects.get_or_create(
                code="BCA501",
                defaults={
                    "name": "Database Management Systems",
                    "classroom": bca_class,
                    "is_active": True,
                },
            )
            sub_websec, _ = Subject.objects.get_or_create(
                code="BCA502",
                defaults={
                    "name": "Web Application Security",
                    "classroom": bca_class,
                    "is_active": True,
                },
            )
            sub_net, _ = Subject.objects.get_or_create(
                code="BCA503",
                defaults={
                    "name": "Computer Networks",
                    "classroom": bca_class,
                    "is_active": True,
                },
            )

            # Faculty assignments
            FacultyAssignment.objects.get_or_create(
                faculty=faculty_profiles["faculty1"], subject=sub_dbms, defaults={"is_active": True}
            )
            FacultyAssignment.objects.get_or_create(
                faculty=faculty_profiles["faculty1"], subject=sub_websec, defaults={"is_active": True}
            )
            FacultyAssignment.objects.get_or_create(
                faculty=faculty_profiles["faculty2"], subject=sub_net, defaults={"is_active": True}
            )

            # Student enrolments (student4 intentionally not enrolled in BCA503 to demo non-enrolled protection)
            for sprof in student_profiles.values():
                StudentEnrolment.objects.get_or_create(
                    student=sprof, subject=sub_dbms, defaults={"is_active": True}
                )
                StudentEnrolment.objects.get_or_create(
                    student=sprof, subject=sub_websec, defaults={"is_active": True}
                )
            for uname in ("student1", "student2", "student3"):
                StudentEnrolment.objects.get_or_create(
                    student=student_profiles[uname], subject=sub_net, defaults={"is_active": True}
                )

            # Seed sample historical closed sessions if none exist yet
            if not AttendanceSession.objects.exists():
                now = timezone.now()
                past_start_1 = now - timedelta(days=2, hours=2)
                past_end_1 = past_start_1 + timedelta(minutes=15)
                s1 = create_attendance_session(
                    faculty_profile=faculty_profiles["faculty1"],
                    subject=sub_dbms,
                    start_time=past_start_1,
                    expiry_time=past_end_1,
                    title="Lecture 01 - Relational Algebra",
                    rotation_interval_seconds=60,
                    actor=faculty_profiles["faculty1"].user,
                )
                s1.status = AttendanceSession.Status.CLOSED
                s1.closed_at = past_end_1
                s1.save(update_fields=["status", "closed_at"])

                for uname, status in [
                    ("student1", AttendanceRecord.Status.PRESENT),
                    ("student2", AttendanceRecord.Status.PRESENT),
                    ("student3", AttendanceRecord.Status.PRESENT),
                    ("student4", AttendanceRecord.Status.ABSENT),
                ]:
                    AttendanceRecord.objects.create(
                        session=s1,
                        student=student_profiles[uname],
                        status=status,
                        source=(
                            AttendanceRecord.Source.QR
                            if status == AttendanceRecord.Status.PRESENT
                            else AttendanceRecord.Source.MANUAL_CORRECTION
                        ),
                        marked_at=past_start_1 + timedelta(minutes=3),
                        last_corrected_by=(
                            faculty_profiles["faculty1"].user
                            if status == AttendanceRecord.Status.ABSENT
                            else None
                        ),
                        last_correction_reason=(
                            "Marked absent after manual roll verification."
                            if status == AttendanceRecord.Status.ABSENT
                            else ""
                        ),
                    )

                past_start_2 = now - timedelta(days=1, hours=1)
                past_end_2 = past_start_2 + timedelta(minutes=15)
                s2 = create_attendance_session(
                    faculty_profile=faculty_profiles["faculty1"],
                    subject=sub_websec,
                    start_time=past_start_2,
                    expiry_time=past_end_2,
                    title="Lecture 01 - CSRF & Session Security",
                    rotation_interval_seconds=60,
                    actor=faculty_profiles["faculty1"].user,
                )
                s2.status = AttendanceSession.Status.CLOSED
                s2.closed_at = past_end_2
                s2.save(update_fields=["status", "closed_at"])

                for uname, status in [
                    ("student1", AttendanceRecord.Status.PRESENT),
                    ("student2", AttendanceRecord.Status.EXCUSED),
                    ("student3", AttendanceRecord.Status.ABSENT),
                    ("student4", AttendanceRecord.Status.PRESENT),
                ]:
                    AttendanceRecord.objects.create(
                        session=s2,
                        student=student_profiles[uname],
                        status=status,
                        source=(
                            AttendanceRecord.Source.QR
                            if status == AttendanceRecord.Status.PRESENT
                            else AttendanceRecord.Source.MANUAL_CORRECTION
                        ),
                        marked_at=past_start_2 + timedelta(minutes=4),
                        last_corrected_by=(
                            faculty_profiles["faculty1"].user
                            if status != AttendanceRecord.Status.PRESENT
                            else None
                        ),
                        last_correction_reason=(
                            "Approved medical leave documented by department."
                            if status == AttendanceRecord.Status.EXCUSED
                            else ("Did not attend lab session." if status == AttendanceRecord.Status.ABSENT else "")
                        ),
                    )

                # Create one active open session for immediate QR demo
                create_attendance_session(
                    faculty_profile=faculty_profiles["faculty1"],
                    subject=sub_dbms,
                    start_time=now - timedelta(minutes=1),
                    expiry_time=now + timedelta(minutes=25),
                    title="Live Demo Session - Normalization",
                    rotation_interval_seconds=60,
                    actor=faculty_profiles["faculty1"].user,
                )

                log_audit_event(
                    event_type=AuditLog.EventType.ATTENDANCE_REJECTED_NOT_ENROLLED,
                    summary="Demo security event: student4 rejected for non-enrolled subject BCA503",
                    actor=student_profiles["student4"].user,
                    related_object_type="Subject",
                    related_object_id=sub_net.id,
                    details={"subject_code": sub_net.code, "student_number": "BCA2026004"},
                )

        self.stdout.write(
            self.style.SUCCESS(
                "Demo data seeded successfully!\n"
                "  Admin   : admin / AdminPass123!\n"
                "  Faculty : faculty1 / FacultyPass123! (and faculty2)\n"
                "  Students: student1 / StudentPass123! (Ritesh Sharma), student2, student3, student4"
            )
        )
