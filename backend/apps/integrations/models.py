from django.db import models
from django.utils import timezone

from shared.models import TenantModel, UUIDModel


class APIKey(TenantModel):
    """One key, one workspace (FR-INT-01). Only the hash is stored."""
    label = models.CharField(max_length=80)
    key_hash = models.CharField(max_length=64, unique=True)
    prefix = models.CharField(max_length=24)
    scopes = models.JSONField(default=list)  # permission codes
    rate_limit_per_minute = models.PositiveIntegerField(default=60)
    created_by = models.ForeignKey("accounts.User", on_delete=models.CASCADE, related_name="+")
    last_used_at = models.DateTimeField(null=True)
    revoked_at = models.DateTimeField(null=True)

    class Meta(TenantModel.Meta):
        db_table = "api_key"


class WebhookEndpoint(TenantModel):
    url = models.URLField(max_length=500)
    secret_encrypted = models.BinaryField()
    event_types = models.JSONField(default=list)
    active = models.BooleanField(default=True)

    class Meta(TenantModel.Meta):
        db_table = "webhook_endpoint"


class WebhookDelivery(TenantModel):
    endpoint = models.ForeignKey(WebhookEndpoint, on_delete=models.CASCADE, related_name="deliveries")
    event_type = models.CharField(max_length=60)
    event_id = models.UUIDField()
    payload = models.JSONField(default=dict)
    status = models.CharField(max_length=10, default="pending")  # pending|delivered|failed
    attempts = models.PositiveIntegerField(default=0)
    response_status = models.PositiveIntegerField(null=True)
    next_attempt_at = models.DateTimeField(default=timezone.now)

    class Meta(TenantModel.Meta):
        db_table = "webhook_delivery"
        constraints = [models.UniqueConstraint(fields=["endpoint", "event_id"], name="uq_delivery_event")]
