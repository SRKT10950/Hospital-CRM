"""Core base models and audit trail."""
import uuid

from django.conf import settings
from django.db import models


class BaseModel(models.Model):
    """Abstract base model with UUID primary key, audit timestamps, user tracking, and version."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    version = models.PositiveIntegerField(default=1)

    class Meta:
        abstract = True


class AuditEvent(models.Model):
    """Immutable audit log for sensitive reads, auth events, and state transitions."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="audit_events",
    )
    action = models.CharField(max_length=100, db_index=True)
    resource_type = models.CharField(max_length=100, db_index=True)
    resource_id = models.CharField(max_length=128, blank=True, db_index=True)
    timestamp = models.DateTimeField(auto_now_add=True, db_index=True)
    request_id = models.CharField(max_length=64, blank=True, db_index=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    changed_fields = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "core_audit_event"
        ordering = ["-timestamp"]
        indexes = [
            models.Index(fields=["resource_type", "resource_id", "-timestamp"]),
        ]

    def __str__(self) -> str:
        return f"{self.timestamp.isoformat()} {self.action} {self.resource_type}:{self.resource_id}"
