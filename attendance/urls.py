from django.urls import path

from attendance import views

app_name = "attendance"

urlpatterns = [
    path("sessions/", views.session_list_view, name="session_list"),
    path("sessions/clear-old/", views.clear_old_sessions_view, name="clear_old_sessions"),
    path(
    "sessions/clean-out-all/",
    views.clean_out_all_sessions_view,
    name="clean_out_all_sessions",
    ),
    path("sessions/create/", views.session_create_view, name="session_create"),
    path("sessions/<int:session_id>/", views.session_detail_view, name="session_detail"),
    path("sessions/<int:session_id>/status.json", views.session_qr_status_json, name="session_qr_status"),
    path("sessions/<int:session_id>/rotate/", views.session_rotate_qr_view, name="session_rotate_qr"),
    path("sessions/<int:session_id>/close/", views.session_close_view, name="session_close"),
    path("sessions/<int:session_id>/cancel/", views.session_cancel_view, name="session_cancel"),
    path("sessions/<int:session_id>/correct/", views.correct_attendance_view, name="correct_attendance"),
    path("scan/", views.scan_qr_view, name="scan"),
    path("submit/", views.submit_attendance_view, name="submit"),
    path("history/", views.student_history_view, name="student_history"),
    path("reports/", views.attendance_report_view, name="reports"),
    path("reports/export.csv", views.attendance_export_csv_view, name="export_csv"),
    path("settings/", views.system_settings_view, name="system_settings"),
]
