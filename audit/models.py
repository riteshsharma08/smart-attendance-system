from django.conf import settings
from django.db import models


class AuditLog(models.Model):
    class EventType(models.TextChoices):
        SESSION_CREATED = "SESSION_CREATED", "Session Created"
        SESSION_CLOSED = "SESSION_CLOSED", "Session Closed"
        SESSION_CANCELLED = "SESSION_CANCELLED", "Session Cancelled"
        QR_ROTATED = "QR_ROTATED", "QR Token Rotated"
        ATTENDANCE_ACCEPTED = "ATTENDANCE_ACCEPTED", "Attendance Accepted"
        ATTENDANCE_REJECTED_EXPIRED = "ATTENDANCE_REJECTED_EXPIRED", "Rejected (Expired Session)"
        ATTENDANCE_REJECTED_NOT_STARTED = "ATTENDANCE_REJECTED_NOT_STARTED", "Rejected (Not Started)"
        ATTENDANCE_REJECTED_CLOSED = "ATTENDANCE_REJECTED_CLOSED", "Rejected (Closed Session)"
        ATTENDANCE_REJECTED_INVALID_TOKEN = "ATTENDANCE_REJECTED_INVALID_TOKEN", "Rejected (Invalid Token)"
        ATTENDANCE_REJECTED_NOT_ENROLLED = "ATTENDANCE_REJECTED_NOT_ENROLLED", "Rejected (Not Enrolled)"
        ATTENDANCE_REJECTED_DUPLICATE = "ATTENDANCE_REJECTED_DUPLICATE", "Rejected (Duplicate)"
        ATTENDANCE_REJECTED_WRONG_ROLE = "ATTENDANCE_REJECTED_WRONG_ROLE", "Rejected (Wrong Role)"
        ATTENDANCE_REJECTED_INACTIVE = "ATTENDANCE_REJECTED_INACTIVE", "Rejected (Inactive Account)"
        ATTENDANCE_REJECTED_RATE_LIMITED = "ATTENDANCE_REJECTED_RATE_LIMITED", "Rejected (Rate Limited)"
        ATTENDANCE_CORRECTED = "ATTENDANCE_CORRECTED", "Attendance Corrected"
        USER_CREATED = "USER_CREATED", "User Created"
        USER_UPDATED = "USER_UPDATED", "User Updated"
        USER_DELETED = "USER_DELETED", "User Deleted"
        SYSTEM_SETTINGS_UPDATED = "SYSTEM_SETTINGS_UPDATED", "System Settings Updated"
        AUDIT_LOG_CLEARED = "AUDIT_LOG_CLEARED", "Audit Logs Cleared"
        SESSION_CLEANUP = "SESSION_CLEANUP", "Old Attendance Sessions Cleaned"

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="audit_events",
    )
    event_type = models.CharField(max_length=48, choices=EventType.choices, db_index=True)
    related_object_type = models.CharField(max_length=64, blank=True, db_index=True)
    related_object_id = models.CharField(max_length=64, blank=True, db_index=True)
    summary = models.CharField(max_length=255)
    details = models.JSONField(default=dict, blank=True)
    client_ip = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self) -> str:
        actor_label = self.actor.username if self.actor else "anonymous"
        return f"[{self.created_at:%Y-%m-%d %H:%M:%S}] {self.event_type} by {actor_label}"
