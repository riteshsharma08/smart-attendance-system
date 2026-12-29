from django.conf import settings
from django.contrib.auth.models import AbstractUser, UserManager
from django.db import models


class CustomUserManager(UserManager):
    def create_superuser(self, username, email=None, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("role", User.Role.ADMIN)
        return super().create_superuser(username, email=email, password=password, **extra_fields)


class User(AbstractUser):
    class Role(models.TextChoices):
        ADMIN = "ADMIN", "Administrator"
        FACULTY = "FACULTY", "Faculty"
        STUDENT = "STUDENT", "Student"

    role = models.CharField(
        max_length=16,
        choices=Role.choices,
        default=Role.STUDENT,
        db_index=True,
    )

    objects = CustomUserManager()

    class Meta:
        ordering = ["username"]

    @property
    def is_admin_role(self) -> bool:
        return self.is_active and (self.role == self.Role.ADMIN or self.is_superuser)

    @property
    def is_faculty_role(self) -> bool:
        return self.is_active and self.role == self.Role.FACULTY

    @property
    def is_student_role(self) -> bool:
        return self.is_active and self.role == self.Role.STUDENT

    @property
    def display_name(self) -> str:
        full_name = self.get_full_name().strip()
        return full_name or self.username

    def __str__(self) -> str:
        return f"{self.display_name} ({self.get_role_display()})"


class FacultyProfile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="faculty_profile",
    )
    faculty_code = models.CharField(max_length=32, unique=True)
    department = models.CharField(max_length=120, blank=True)
    phone = models.CharField(max_length=20, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["faculty_code"]

    def __str__(self) -> str:
        return f"{self.faculty_code} - {self.user.display_name}"


class StudentProfile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="student_profile",
    )
    student_number = models.CharField(max_length=32, unique=True)
    roll_number = models.CharField(max_length=32, blank=True)
    classroom = models.ForeignKey(
        "academics.Classroom",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="students",
    )
    phone = models.CharField(max_length=20, blank=True)
    guardian_contact = models.CharField(max_length=64, blank=True)
    is_approved = models.BooleanField(
    default=True,
    db_index=True,
    help_text="Whether the student has been approved by faculty.",
    )
    approval_notice_pending = models.BooleanField(
    default=False,
    help_text="Whether the student should see an approval notification.",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["student_number"]

    def __str__(self) -> str:
        return f"{self.student_number} - {self.user.display_name}"
