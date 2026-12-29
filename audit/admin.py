from django.contrib import admin

from audit.models import AuditLog


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "event_type", "actor", "related_object_type", "related_object_id", "summary")
    list_filter = ("event_type", "related_object_type", "created_at")
    search_fields = ("summary", "actor__username", "related_object_id")
    readonly_fields = (
        "created_at",
        "event_type",
        "actor",
        "related_object_type",
        "related_object_id",
        "summary",
        "details",
        "client_ip",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
