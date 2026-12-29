from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from academics.models import AcademicYear, Classroom, Semester, Subject
from accounts.models import FacultyProfile, StudentProfile, User
from attendance.services import submit_qr_attendance


class AccountsAndPermissionsTests(TestCase):
    def setUp(self):
        self.year = AcademicYear.objects.create(name="2026-2027")
        self.sem = Semester.objects.create(academic_year=self.year, name="Sem V", number=5)
        self.classroom = Classroom.objects.create(name="BCA III", academic_year=self.year, semester=self.sem)

        self.admin = User.objects.create_user(username="adm", password="Password123!", role=User.Role.ADMIN)
        self.faculty = User.objects.create_user(username="fac", password="Password123!", role=User.Role.FACULTY)
        FacultyProfile.objects.create(user=self.faculty, faculty_code="F001")

        self.student = User.objects.create_user(
            username="stu", password="Password123!", first_name="Ritesh", role=User.Role.STUDENT
        )
        self.student_profile = StudentProfile.objects.create(
            user=self.student, student_number="BCA001", roll_number="01", classroom=self.classroom
        )

        self.inactive_student = User.objects.create_user(
            username="inact", password="Password123!", role=User.Role.STUDENT, is_active=False
        )
        StudentProfile.objects.create(user=self.inactive_student, student_number="BCA999", classroom=self.classroom)

    def test_inactive_account_cannot_login_or_submit(self):
        login_resp = self.client.post(
            reverse("accounts:login"),
            data={"username": "inact", "password": "Password123!"},
        )
        self.assertEqual(login_resp.status_code, 200)
        self.assertFalse(login_resp.wsgi_request.user.is_authenticated)

        res = submit_qr_attendance(
            user=self.inactive_student,
            session_public_id="00000000-0000-0000-0000-000000000000",
            submitted_token="abc",
        )
        self.assertFalse(res.accepted)
        self.assertEqual(res.code, "INACTIVE_ACCOUNT")

    def test_wrong_role_access_denied(self):
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(reverse("accounts:user_list")).status_code, 403)
        self.assertEqual(self.client.get(reverse("audit:log_list")).status_code, 403)
        self.assertEqual(self.client.get(reverse("attendance:session_create")).status_code, 403)

        self.client.force_login(self.faculty)
        self.assertEqual(self.client.get(reverse("accounts:user_list")).status_code, 403)
        self.assertEqual(self.client.get(reverse("audit:log_list")).status_code, 403)
        self.assertEqual(self.client.get(reverse("attendance:system_settings")).status_code, 403)

    def test_student_profile_update_cannot_modify_role_or_student_number(self):
        self.client.force_login(self.student)
        resp = self.client.post(
            reverse("accounts:profile"),
            data={
                "first_name": "Ritesh",
                "last_name": "Sharma",
                "email": "ritesh@example.edu",
                "phone": "9876543210",
                "guardian_contact": "Parent 9999999999",
                "role": User.Role.ADMIN,
                "student_number": "HACKED999",
            },
        )
        self.assertEqual(resp.status_code, 302)
        self.student.refresh_from_db()
        self.student_profile.refresh_from_db()
        self.assertEqual(self.student.role, User.Role.STUDENT)
        self.assertEqual(self.student_profile.student_number, "BCA001")
        self.assertEqual(self.student_profile.phone, "9876543210")

    def test_non_student_cannot_submit_qr_attendance(self):
        res = submit_qr_attendance(
            user=self.faculty,
            session_public_id="00000000-0000-0000-0000-000000000000",
            submitted_token="abc",
        )
        self.assertFalse(res.accepted)
        self.assertEqual(res.code, "WRONG_ROLE")
