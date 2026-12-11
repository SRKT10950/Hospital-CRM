"""Audit logging helper."""
from typing import Any

from django.http import HttpRequest

from apps.core.models import AuditEvent


def _get_client_ip(request: HttpRequest | None) -> str | None:
    if request is None:
        return None
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


def record_audit_event(
    *,
    action: str,
    resource_type: str,
    resource_id: str = "",
    actor: Any = None,
    request: HttpRequest | None = None,
    changed_fields: dict[str, Any] | None = None,
) -> AuditEvent:
    """Create an AuditEvent record. Avoid passing raw clinical text or secrets in changed_fields."""
    resolved_actor = actor
    if resolved_actor is None and request is not None:
        user = getattr(request, "user", None)
        if user is not None and getattr(user, "is_authenticated", False):
            resolved_actor = user

    request_id = getattr(request, "request_id", "") if request is not None else ""
    return AuditEvent.objects.create(
        actor=resolved_actor,
        action=action,
        resource_type=resource_type,
        resource_id=str(resource_id) if resource_id else "",
        request_id=request_id,
        ip_address=_get_client_ip(request),
        changed_fields=changed_fields or {},
    )
