import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from academics.models import Subject
from accounts.models import FacultyProfile, StudentProfile


class SystemSetting(models.Model):
    """Singleton application settings managed by administrators."""

    default_session_duration_minutes = models.PositiveIntegerField(default=15)
    default_qr_rotation_seconds = models.PositiveIntegerField(
        default=60,
        help_text="Seconds between automatic QR token rotations. Set to 0 to disable automatic rotation.",
    )
    low_attendance_threshold_percent = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=75.00,
    )
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="updated_system_settings",
    )

    class Meta:
        verbose_name = "System Setting"
        verbose_name_plural = "System Settings"

    @classmethod
    def get_solo(cls) -> "SystemSetting":
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    def __str__(self) -> str:
        return (
            f"Settings (Duration={self.default_session_duration_minutes}m, "
            f"Rotation={self.default_qr_rotation_seconds}s, "
            f"Threshold={self.low_attendance_threshold_percent}%)"
        )


class AttendanceSession(models.Model):
    class Status(models.TextChoices):
        OPEN = "OPEN", "Open"
        CLOSED = "CLOSED", "Closed"
        CANCELLED = "CANCELLED", "Cancelled"

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False, db_index=True)
    subject = models.ForeignKey(
        Subject,
        on_delete=models.PROTECT,
        related_name="attendance_sessions",
    )
    faculty = models.ForeignKey(
    FacultyProfile,
    on_delete=models.SET_NULL,
    null=True,
    blank=True,
    related_name="attendance_sessions",
    )
    title = models.CharField(max_length=150, blank=True)
    start_time = models.DateTimeField(db_index=True)
    expiry_time = models.DateTimeField(db_index=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.OPEN,
        db_index=True,
    )
    token_hash = models.CharField(max_length=64, db_index=True)
    token_nonce = models.CharField(max_length=64)
    rotation_interval_seconds = models.PositiveIntegerField(default=60)
    token_rotated_at = models.DateTimeField(default=timezone.now)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-start_time", "-id"]

    def clean(self):
        if self.start_time and self.expiry_time and self.expiry_time <= self.start_time:
            raise ValidationError("Session expiry time must be after start time.")

    def is_before_start(self, now=None) -> bool:
        now = now or timezone.now()
        return now < self.start_time

    def is_expired(self, now=None) -> bool:
        now = now or timezone.now()
        return now > self.expiry_time

    def is_currently_open(self, now=None) -> bool:
        now = now or timezone.now()
        return (
            self.status == self.Status.OPEN
            and not self.is_before_start(now)
            and not self.is_expired(now)
        )

    @property
    def effective_status(self) -> str:
        if self.status == self.Status.OPEN:
            now = timezone.now()
            if self.is_expired(now):
                return "EXPIRED"
            if self.is_before_start(now):
                return "SCHEDULED"
        return self.status

    @property
    def effective_status_label(self) -> str:
        mapping = {
            "OPEN": "Open",
            "CLOSED": "Closed",
            "CANCELLED": "Cancelled",
            "EXPIRED": "Expired",
            "SCHEDULED": "Scheduled",
        }
        return mapping.get(self.effective_status, self.get_status_display())

    def __str__(self) -> str:
        label = self.title or f"{self.subject.code} Session"
        return f"{label} ({self.start_time:%Y-%m-%d %H:%M})"


class AttendanceRecord(models.Model):
    class Status(models.TextChoices):
        PRESENT = "PRESENT", "Present"
        ABSENT = "ABSENT", "Absent"
        EXCUSED = "EXCUSED", "Excused"

    class Source(models.TextChoices):
        QR = "QR", "QR Scan"
        MANUAL_CORRECTION = "MANUAL_CORRECTION", "Authorised Manual Correction"

    session = models.ForeignKey(
        AttendanceSession,
        on_delete=models.PROTECT,
        related_name="records",
    )
    student = models.ForeignKey(
        StudentProfile,
        on_delete=models.PROTECT,
        related_name="attendance_records",
    )
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.PRESENT,
        db_index=True,
    )
    source = models.CharField(
        max_length=24,
        choices=Source.choices,
        default=Source.QR,
    )
    marked_at = models.DateTimeField(default=timezone.now)
    last_corrected_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="corrected_attendance_records",
    )
    last_correction_reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["student__student_number", "-marked_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["session", "student"],
                name="uniq_attendance_record_per_session_student",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.student.student_number} | {self.session.subject.code} | {self.status}"
