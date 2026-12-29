import time
from typing import Any

from django.conf import settings
from django.db import OperationalError

from audit.models import AuditLog

_FORBIDDEN_DETAIL_KEYS = {
    "token",
    "raw_token",
    "password",
    "secret",
    "secret_key",
    "csrfmiddlewaretoken",
}


def _sanitize_details(details: dict[str, Any] | None) -> dict[str, Any]:
    if not details:
        return {}
    clean: dict[str, Any] = {}
    for key, value in details.items():
        if str(key).lower() in _FORBIDDEN_DETAIL_KEYS:
            continue
        clean[str(key)] = value
    return clean


def extract_client_ip(request) -> str | None:
    if request is None or not getattr(settings, "ATTENDANCE_LOG_CLIENT_IP", False):
        return None
    forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")
    if forwarded_for:
        return forwarded_for.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


def log_audit_event(
    *,
    event_type: str,
    summary: str,
    actor=None,
    related_object_type: str = "",
    related_object_id: Any = "",
    details: dict[str, Any] | None = None,
    request=None,
) -> AuditLog:
    """Record a safe, immutable audit event without storing secrets or raw tokens."""
    safe_actor = actor if getattr(actor, "is_authenticated", False) else None
    sanitized = _sanitize_details(details)
    client_ip = extract_client_ip(request)
    obj_id = str(related_object_id) if related_object_id != "" else ""

    for attempt in range(4):
        try:
            return AuditLog.objects.create(
                actor=safe_actor,
                event_type=event_type,
                related_object_type=related_object_type,
                related_object_id=obj_id,
                summary=summary[:255],
                details=sanitized,
                client_ip=client_ip,
            )
        except OperationalError:
            if attempt == 3:
                raise
            time.sleep(0.05 * (attempt + 1))
