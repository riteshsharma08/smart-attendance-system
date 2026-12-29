import threading
from datetime import timedelta

from django.core.cache import cache
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, connection
from django.test import TestCase, TransactionTestCase, override_settings
from django.urls import reverse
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
from attendance.services import (
    calculate_student_subject_stats,
    close_attendance_session,
    correct_attendance_record,
    create_attendance_session,
    derive_session_token,
    get_or_rotate_active_token,
    submit_qr_attendance,
)
from audit.models import AuditLog
from core.utils import sanitize_csv_cell


class AttendanceWorkflowAndSecurityTests(TestCase):
    def setUp(self):
        cache.clear()
        SystemSetting.get_solo()

        self.year = AcademicYear.objects.create(name="2026-2027", is_active=True)
        self.semester = Semester.objects.create(academic_year=self.year, name="Sem V", number=5)
        self.classroom = Classroom.objects.create(
            name="BCA Third Year", academic_year=self.year, semester=self.semester
        )

        self.admin_user = User.objects.create_user(
            username="admin1", password="Password123!", role=User.Role.ADMIN, is_staff=True
        )

        self.faculty_user = User.objects.create_user(
            username="fac1", password="Password123!", first_name="Anita", last_name="Verma", role=User.Role.FACULTY
        )
        self.faculty_profile = FacultyProfile.objects.create(
            user=self.faculty_user, faculty_code="FAC01", department="CS"
        )

        self.other_faculty_user = User.objects.create_user(
            username="fac2", password="Password123!", role=User.Role.FACULTY
        )
        self.other_faculty_profile = FacultyProfile.objects.create(
            user=self.other_faculty_user, faculty_code="FAC02", department="IT"
        )

        self.student_user = User.objects.create_user(
            username="stu1", password="Password123!", first_name="Ritesh", last_name="Sharma", role=User.Role.STUDENT
        )
        self.student_profile = StudentProfile.objects.create(
            user=self.student_user, student_number="BCA2026001", roll_number="01", classroom=self.classroom
        )

        self.other_student_user = User.objects.create_user(
            username="stu2", password="Password123!", first_name="Priya", last_name="Nair", role=User.Role.STUDENT
        )
        self.other_student_profile = StudentProfile.objects.create(
            user=self.other_student_user, student_number="BCA2026002", roll_number="02", classroom=self.classroom
        )

        self.subject = Subject.objects.create(
            code="BCA501", name="DBMS", classroom=self.classroom, is_active=True
        )
        self.unassigned_subject = Subject.objects.create(
            code="BCA509", name="Elective AI", classroom=self.classroom, is_active=True
        )

        FacultyAssignment.objects.create(faculty=self.faculty_profile, subject=self.subject, is_active=True)
        FacultyAssignment.objects.create(
            faculty=self.other_faculty_profile, subject=self.unassigned_subject, is_active=True
        )

        StudentEnrolment.objects.create(student=self.student_profile, subject=self.subject, is_active=True)

    def _create_open_session(self, minutes_offset_start=-1, minutes_duration=15, rotation=60):
        now = timezone.now()
        session = create_attendance_session(
            faculty_profile=self.faculty_profile,
            subject=self.subject,
            start_time=now + timedelta(minutes=minutes_offset_start),
            expiry_time=now + timedelta(minutes=minutes_offset_start + minutes_duration),
            title="Test Lecture",
            rotation_interval_seconds=rotation,
            actor=self.faculty_user,
        )
        raw_token = derive_session_token(session.public_id, session.token_nonce)
        return session, raw_token

    def test_tc01_enrolled_student_submits_open_session_success(self):
        session, raw_token = self._create_open_session()
        self.client.force_login(self.student_user)

        resp = self.client.post(
            reverse("attendance:submit"),
            data={"session": str(session.public_id), "token": raw_token},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(AttendanceRecord.objects.filter(session=session, student=self.student_profile).count(), 1)
        record = AttendanceRecord.objects.get(session=session, student=self.student_profile)
        self.assertEqual(record.status, AttendanceRecord.Status.PRESENT)
        self.assertEqual(record.source, AttendanceRecord.Source.QR)
        self.assertTrue(
            AuditLog.objects.filter(event_type=AuditLog.EventType.ATTENDANCE_ACCEPTED, actor=self.student_user).exists()
        )
        # Ensure raw token is never written to audit logs
        for log in AuditLog.objects.all():
            self.assertNotIn(raw_token, str(log.details))
            self.assertNotIn(raw_token, log.summary)

    def test_tc02_expired_session_rejected_and_logged(self):
        now = timezone.now()
        session = create_attendance_session(
            faculty_profile=self.faculty_profile,
            subject=self.subject,
            start_time=now - timedelta(minutes=30),
            expiry_time=now - timedelta(minutes=5),
            title="Expired Lecture",
            actor=self.faculty_user,
        )
        raw_token = derive_session_token(session.public_id, session.token_nonce)

        result = submit_qr_attendance(
            user=self.student_user,
            session_public_id=str(session.public_id),
            submitted_token=raw_token,
        )
        self.assertFalse(result.accepted)
        self.assertEqual(result.code, "SESSION_EXPIRED")
        self.assertEqual(AttendanceRecord.objects.filter(session=session).count(), 0)
        self.assertTrue(
            AuditLog.objects.filter(
                event_type=AuditLog.EventType.ATTENDANCE_REJECTED_EXPIRED,
                actor=self.student_user,
            ).exists()
        )

    def test_tc03_closed_session_rejected(self):
        session, raw_token = self._create_open_session()
        close_attendance_session(session, actor=self.faculty_user)

        result = submit_qr_attendance(
            user=self.student_user,
            session_public_id=str(session.public_id),
            submitted_token=raw_token,
        )
        self.assertFalse(result.accepted)
        self.assertEqual(result.code, "SESSION_CLOSED")
        self.assertEqual(AttendanceRecord.objects.filter(session=session).count(), 0)
        self.assertTrue(
            AuditLog.objects.filter(
                event_type=AuditLog.EventType.ATTENDANCE_REJECTED_CLOSED,
                actor=self.student_user,
            ).exists()
        )

    def test_tc04_non_enrolled_student_rejected_and_logged(self):
        session, raw_token = self._create_open_session()
        # other_student_profile is NOT enrolled in self.subject
        result = submit_qr_attendance(
            user=self.other_student_user,
            session_public_id=str(session.public_id),
            submitted_token=raw_token,
        )
        self.assertFalse(result.accepted)
        self.assertEqual(result.code, "NOT_ENROLLED")
        self.assertEqual(AttendanceRecord.objects.filter(session=session).count(), 0)
        self.assertTrue(
            AuditLog.objects.filter(
                event_type=AuditLog.EventType.ATTENDANCE_REJECTED_NOT_ENROLLED,
                actor=self.other_student_user,
            ).exists()
        )

    def test_tc05_duplicate_submission_prevented(self):
        session, raw_token = self._create_open_session()
        first = submit_qr_attendance(
            user=self.student_user,
            session_public_id=str(session.public_id),
            submitted_token=raw_token,
        )
        second = submit_qr_attendance(
            user=self.student_user,
            session_public_id=str(session.public_id),
            submitted_token=raw_token,
        )
        self.assertTrue(first.accepted)
        self.assertFalse(second.accepted)
        self.assertEqual(second.code, "ALREADY_RECORDED")
        self.assertEqual(AttendanceRecord.objects.filter(session=session, student=self.student_profile).count(), 1)
        self.assertTrue(
            AuditLog.objects.filter(
                event_type=AuditLog.EventType.ATTENDANCE_REJECTED_DUPLICATE,
                actor=self.student_user,
            ).exists()
        )

    def test_tc07_unauthenticated_scan_redirects_to_login_and_revalidates(self):
        session, raw_token = self._create_open_session()
        scan_url = f"{reverse('attendance:scan')}?session={session.public_id}&token={raw_token}"

        resp = self.client.get(scan_url)
        self.assertEqual(resp.status_code, 302)
        self.assertIn(reverse("accounts:login"), resp.url)
        self.assertIn("next=", resp.url)

        # Follow login flow preserving next URL
        login_resp = self.client.post(
            resp.url,
            data={"username": "stu1", "password": "Password123!", "next": scan_url},
            follow=True,
        )
        self.assertEqual(login_resp.status_code, 200)
        self.assertContains(login_resp, "Submit My Attendance")

    def test_tc08_student_cannot_view_other_students_attendance(self):
        session, raw_token = self._create_open_session()
        submit_qr_attendance(
            user=self.student_user,
            session_public_id=str(session.public_id),
            submitted_token=raw_token,
        )
        self.client.force_login(self.other_student_user)

        # Other student's history must never contain stu1's record
        history_resp = self.client.get(reverse("attendance:student_history"))
        self.assertEqual(history_resp.status_code, 200)
        self.assertNotContains(history_resp, "BCA2026001")

        # Other student cannot access faculty/admin session detail or report pages
        detail_resp = self.client.get(reverse("attendance:session_detail", args=[session.id]))
        self.assertEqual(detail_resp.status_code, 403)
        report_resp = self.client.get(reverse("attendance:reports"))
        self.assertEqual(report_resp.status_code, 403)

    def test_tc09_faculty_correction_without_reason_refused(self):
        session, _ = self._create_open_session()
        with self.assertRaises(ValidationError):
            correct_attendance_record(
                session=session,
                student=self.student_profile,
                new_status=AttendanceRecord.Status.PRESENT,
                reason="   ",
                actor=self.faculty_user,
            )

        self.client.force_login(self.faculty_user)
        resp = self.client.post(
            reverse("attendance:correct_attendance", args=[session.id]),
            data={
                "student_id": self.student_profile.id,
                "status": AttendanceRecord.Status.PRESENT,
                "reason": "",
            },
        )
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(AttendanceRecord.objects.filter(session=session).count(), 0)
        self.assertFalse(AuditLog.objects.filter(event_type=AuditLog.EventType.ATTENDANCE_CORRECTED).exists())

    def test_faculty_correction_with_reason_records_before_after_audit(self):
        session, _ = self._create_open_session()
        record = correct_attendance_record(
            session=session,
            student=self.student_profile,
            new_status=AttendanceRecord.Status.EXCUSED,
            reason="Verified medical certificate submitted",
            actor=self.faculty_user,
        )
        self.assertEqual(record.status, AttendanceRecord.Status.EXCUSED)
        self.assertEqual(record.source, AttendanceRecord.Source.MANUAL_CORRECTION)
        audit = AuditLog.objects.get(event_type=AuditLog.EventType.ATTENDANCE_CORRECTED)
        self.assertEqual(audit.details["before_status"], "NONE")
        self.assertEqual(audit.details["after_status"], "EXCUSED")
        self.assertEqual(audit.details["reason"], "Verified medical certificate submitted")

    def test_tc10_non_faculty_csv_export_denied(self):
        self.client.force_login(self.student_user)
        resp = self.client.get(reverse("attendance:export_csv"))
        self.assertEqual(resp.status_code, 403)

    def test_faculty_cannot_access_unassigned_subject(self):
        self.client.force_login(self.faculty_user)
        # Attempting to create session for unassigned subject raises PermissionDenied
        now = timezone.now()
        with self.assertRaises(PermissionDenied):
            create_attendance_session(
                faculty_profile=self.faculty_profile,
                subject=self.unassigned_subject,
                start_time=now,
                expiry_time=now + timedelta(minutes=15),
                actor=self.faculty_user,
            )

        # Attempting to filter reports or export CSV for unassigned subject returns 403
        rep_resp = self.client.get(f"{reverse('attendance:reports')}?subject={self.unassigned_subject.id}")
        self.assertEqual(rep_resp.status_code, 403)
        csv_resp = self.client.get(f"{reverse('attendance:export_csv')}?subject={self.unassigned_subject.id}")
        self.assertEqual(csv_resp.status_code, 403)

    def test_qr_token_rotation_invalidates_old_token(self):
        session, old_token = self._create_open_session()
        rotated_session, new_token, was_rotated = get_or_rotate_active_token(
            session, force=True, actor=self.faculty_user
        )
        self.assertTrue(was_rotated)
        self.assertNotEqual(old_token, new_token)

        old_res = submit_qr_attendance(
            user=self.student_user,
            session_public_id=str(rotated_session.public_id),
            submitted_token=old_token,
        )
        self.assertFalse(old_res.accepted)
        self.assertEqual(old_res.code, "INVALID_TOKEN")

        new_res = submit_qr_attendance(
            user=self.student_user,
            session_public_id=str(rotated_session.public_id),
            submitted_token=new_token,
        )
        self.assertTrue(new_res.accepted)

    def test_malformed_session_and_invalid_token_rejected(self):
        res_malformed = submit_qr_attendance(
            user=self.student_user,
            session_public_id="not-a-uuid",
            submitted_token="anything",
        )
        self.assertFalse(res_malformed.accepted)
        self.assertEqual(res_malformed.code, "INVALID_SESSION")

        session, _ = self._create_open_session()
        res_bad_token = submit_qr_attendance(
            user=self.student_user,
            session_public_id=str(session.public_id),
            submitted_token="tampered-token-123",
        )
        self.assertFalse(res_bad_token.accepted)
        self.assertEqual(res_bad_token.code, "INVALID_TOKEN")

    def test_attendance_percentage_calculation_and_excused_cancelled_handling(self):
        # Zero sessions -> 0.0% (no division by zero)
        stats_zero = calculate_student_subject_stats(student=self.student_profile, subject=self.subject)
        self.assertEqual(stats_zero["completed_sessions"], 0)
        self.assertEqual(stats_zero["percentage"], 0.0)

        now = timezone.now()
        # 1) Present closed session
        s1 = create_attendance_session(
            faculty_profile=self.faculty_profile,
            subject=self.subject,
            start_time=now - timedelta(days=3),
            expiry_time=now - timedelta(days=3) + timedelta(minutes=15),
            actor=self.faculty_user,
        )
        close_attendance_session(s1, actor=self.faculty_user)
        AttendanceRecord.objects.create(session=s1, student=self.student_profile, status=AttendanceRecord.Status.PRESENT)

        # 2) Absent expired session (no record)
        create_attendance_session(
            faculty_profile=self.faculty_profile,
            subject=self.subject,
            start_time=now - timedelta(days=2),
            expiry_time=now - timedelta(days=2) + timedelta(minutes=15),
            actor=self.faculty_user,
        )

        # 3) Excused closed session
        s3 = create_attendance_session(
            faculty_profile=self.faculty_profile,
            subject=self.subject,
            start_time=now - timedelta(days=1),
            expiry_time=now - timedelta(days=1) + timedelta(minutes=15),
            actor=self.faculty_user,
        )
        close_attendance_session(s3, actor=self.faculty_user)
        AttendanceRecord.objects.create(session=s3, student=self.student_profile, status=AttendanceRecord.Status.EXCUSED)

        # 4) Cancelled session (excluded)
        s4 = create_attendance_session(
            faculty_profile=self.faculty_profile,
            subject=self.subject,
            start_time=now - timedelta(hours=5),
            expiry_time=now - timedelta(hours=4),
            actor=self.faculty_user,
        )
        s4.status = AttendanceSession.Status.CANCELLED
        s4.save(update_fields=["status"])

        stats = calculate_student_subject_stats(student=self.student_profile, subject=self.subject)
        self.assertEqual(stats["completed_sessions"], 3)
        self.assertEqual(stats["present_count"], 1)
        self.assertEqual(stats["absent_count"], 1)
        self.assertEqual(stats["excused_count"], 1)
        self.assertEqual(stats["effective_total"], 2)  # 3 completed - 1 excused
        self.assertEqual(stats["percentage"], 50.0)
        self.assertTrue(stats["is_low"])

    def test_csv_formula_injection_escaping(self):
        self.assertEqual(sanitize_csv_cell("=CMD()"), "'=CMD()")
        self.assertEqual(sanitize_csv_cell("+1+1"), "'+1+1")
        self.assertEqual(sanitize_csv_cell("-2+3"), "'-2+3")
        self.assertEqual(sanitize_csv_cell("@SUM(A1:A2)"), "'@SUM(A1:A2)")
        self.assertEqual(sanitize_csv_cell("Normal Text"), "Normal Text")

    @override_settings(ATTENDANCE_RATE_LIMIT_MAX_ATTEMPTS=2, ATTENDANCE_RATE_LIMIT_WINDOW_SECONDS=60)
    def test_rate_limiting_blocks_excessive_attempts(self):
        session, _ = self._create_open_session()
        submit_qr_attendance(user=self.student_user, session_public_id=str(session.public_id), submitted_token="bad1")
        submit_qr_attendance(user=self.student_user, session_public_id=str(session.public_id), submitted_token="bad2")
        res3 = submit_qr_attendance(
            user=self.student_user, session_public_id=str(session.public_id), submitted_token="bad3"
        )
        self.assertFalse(res3.accepted)
        self.assertEqual(res3.code, "RATE_LIMITED")


class ConcurrencyDuplicatePreventionTests(TransactionTestCase):
    def setUp(self):
        cache.clear()
        year = AcademicYear.objects.create(name="2026-2027", is_active=True)
        sem = Semester.objects.create(academic_year=year, name="Sem V", number=5)
        classroom = Classroom.objects.create(name="BCA III", academic_year=year, semester=sem)

        self.faculty_user = User.objects.create_user(
            username="confac", password="Password123!", role=User.Role.FACULTY
        )
        self.faculty = FacultyProfile.objects.create(user=self.faculty_user, faculty_code="CFAC1")

        self.student_user = User.objects.create_user(
            username="constu", password="Password123!", role=User.Role.STUDENT
        )
        self.student = StudentProfile.objects.create(
            user=self.student_user, student_number="CBCA01", classroom=classroom
        )

        self.subject = Subject.objects.create(code="CS101", name="Concurrency", classroom=classroom)
        FacultyAssignment.objects.create(faculty=self.faculty, subject=self.subject, is_active=True)
        StudentEnrolment.objects.create(student=self.student, subject=self.subject, is_active=True)

        now = timezone.now()
        self.session = create_attendance_session(
            faculty_profile=self.faculty,
            subject=self.subject,
            start_time=now - timedelta(minutes=1),
            expiry_time=now + timedelta(minutes=15),
            actor=self.faculty_user,
        )
        self.raw_token = derive_session_token(self.session.public_id, self.session.token_nonce)

    def test_tc06_database_unique_constraint_and_concurrent_submissions(self):
        # 1) Direct DB constraint check
        AttendanceRecord.objects.create(session=self.session, student=self.student)
        with self.assertRaises(IntegrityError):
            AttendanceRecord.objects.create(session=self.session, student=self.student)

        AttendanceRecord.objects.all().delete()

        # 2) Rapid concurrent threaded submission check
        results = []
        barrier = threading.Barrier(4)

        def worker():
            try:
                barrier.wait(timeout=5)
                res = submit_qr_attendance(
                    user=self.student_user,
                    session_public_id=str(self.session.public_id),
                    submitted_token=self.raw_token,
                )
                results.append(res.accepted)
            finally:
                connection.close()

        threads = [threading.Thread(target=worker) for _ in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        self.assertEqual(AttendanceRecord.objects.filter(session=self.session, student=self.student).count(), 1)
        self.assertEqual(results.count(True), 1)
