import uuid

from django.db import models
from django.utils import timezone


class UUIDModel(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        abstract = True
        ordering = ["-created_at"]


class TenantModel(UUIDModel):
    """Every customer record belongs to exactly one workspace (FR-DAT-01). RLS is applied automatically."""
    workspace = models.ForeignKey("tenancy.Workspace", on_delete=models.CASCADE, related_name="+")

    class Meta(UUIDModel.Meta):
        abstract = True


class OutboxEvent(UUIDModel):
    """Domain events written in the same transaction as the change (NFR-REL-03)."""
    workspace = models.ForeignKey("tenancy.Workspace", null=True, on_delete=models.CASCADE, related_name="+")
    aggregate_type = models.CharField(max_length=60)
    aggregate_id = models.UUIDField()
    event_type = models.CharField(max_length=80)
    payload = models.JSONField(default=dict)
    published_at = models.DateTimeField(null=True)
    available_at = models.DateTimeField(default=timezone.now)
    attempts = models.PositiveIntegerField(default=0)
    failed_at = models.DateTimeField(null=True)
    last_error = models.TextField(blank=True)

    class Meta:
        db_table = "outbox_event"
        ordering = ["created_at"]
        indexes = [models.Index(fields=["workspace", "published_at", "available_at"])]
