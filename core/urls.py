from django.urls import path

from core import views

app_name = "core"

urlpatterns = [
    path("", views.home_view, name="home"),
    path("dashboard/", views.dashboard_view, name="dashboard"),
    path("manual-fallback/", views.manual_fallback_guide_view, name="manual_fallback"),
]
