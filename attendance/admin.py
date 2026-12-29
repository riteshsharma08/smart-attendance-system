from django.contrib import admin

from attendance.models import AttendanceRecord, AttendanceSession, SystemSetting


@admin.register(SystemSetting)
class SystemSettingAdmin(admin.ModelAdmin):
    list_display = (
        "default_session_duration_minutes",
        "default_qr_rotation_seconds",
        "low_attendance_threshold_percent",
        "updated_at",
    )


@admin.register(AttendanceSession)
class AttendanceSessionAdmin(admin.ModelAdmin):
    list_display = ("subject", "faculty", "start_time", "expiry_time", "status", "rotation_interval_seconds")
    list_filter = ("status", "subject")
    readonly_fields = ("public_id", "token_hash", "token_nonce", "token_rotated_at")


@admin.register(AttendanceRecord)
class AttendanceRecordAdmin(admin.ModelAdmin):
    list_display = ("session", "student", "status", "source", "marked_at")
    list_filter = ("status", "source", "session__subject")
