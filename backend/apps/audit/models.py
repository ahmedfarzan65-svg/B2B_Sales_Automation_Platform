from django.db import models

from shared.models import UUIDModel


class AuditEvent(UUIDModel):
    """Append-only (the runtime role has no UPDATE/DELETE on this table)."""
    workspace = models.ForeignKey("tenancy.Workspace", null=True, on_delete=models.CASCADE, related_name="+")
    actor = models.ForeignKey("accounts.User", null=True, on_delete=models.DO_NOTHING, related_name="+",
                              db_constraint=False)
    actor_type = models.CharField(max_length=12, default="user")  # user|system|api_key|ai|staff
    action = models.CharField(max_length=80)
    target_type = models.CharField(max_length=60, blank=True)
    target_id = models.CharField(max_length=64, blank=True)
    metadata = models.JSONField(default=dict)
    ip_hash = models.CharField(max_length=64, blank=True)

    class Meta:
        db_table = "audit_event"
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["workspace", "-created_at"])]
