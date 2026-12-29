from django.contrib import messages
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.shortcuts import render, redirect
from django.views.decorators.http import require_POST

from accounts.decorators import admin_required
from audit.models import AuditLog
from audit.services import log_audit_event


@admin_required
def audit_log_list_view(request):
    event_type = request.GET.get("event_type", "").strip()
    query = request.GET.get("q", "").strip()
    date_from = request.GET.get("date_from", "").strip()
    date_to = request.GET.get("date_to", "").strip()

    logs = AuditLog.objects.select_related("actor").all()
    if event_type in AuditLog.EventType.values:
        logs = logs.filter(event_type=event_type)
    if query:
        logs = logs.filter(
            Q(summary__icontains=query)
            | Q(actor__username__icontains=query)
            | Q(related_object_type__icontains=query)
            | Q(related_object_id__icontains=query)
        )
    if date_from:
        logs = logs.filter(created_at__date__gte=date_from)
    if date_to:
        logs = logs.filter(created_at__date__lte=date_to)

    paginator = Paginator(logs, 30)
    page_obj = paginator.get_page(request.GET.get("page"))

    return render(
        request,
        "audit/audit_log_list.html",
        {
            "page_obj": page_obj,
            "event_choices": AuditLog.EventType.choices,
            "selected_event_type": event_type,
            "query": query,
            "date_from": date_from,
            "date_to": date_to,
        },
    )

@admin_required
@require_POST
def audit_log_reset_view(request):
    with transaction.atomic():
        # Count existing logs before deletion.
        deleted_count = AuditLog.objects.count()

        # Permanently delete all existing audit logs.
        AuditLog.objects.all().delete()

        # Record the reset event after deletion.
        log_audit_event(
            event_type=AuditLog.EventType.AUDIT_LOG_CLEARED,
            summary="All audit logs were cleared by administrator.",
            actor=request.user,
            related_object_type="AuditLog",
            related_object_id="",
            details={
                "deleted_entries": deleted_count,
                "deleted_by": request.user.username,
            },
            request=request,
        )

    messages.success(
        request,
        f"Audit logs reset successfully. {deleted_count} old entries deleted."
    )

    return redirect("audit:log_list")
