from attendance.models import SystemSetting


def app_context(request):
    """Expose non-sensitive global app context to all templates."""
    low_threshold = 75.0
    try:
        setting = SystemSetting.objects.first()
        if setting is not None:
            low_threshold = float(setting.low_attendance_threshold_percent)
    except Exception:
        pass
    return {
      "APP_TITLE": "ProxyShield - Smart QR Attendance System",
        "APP_SHORT_TITLE": "ProxyShield",
        "LOW_ATTENDANCE_THRESHOLD": low_threshold,
    }
