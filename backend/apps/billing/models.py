from django.db import models
from django.utils import timezone

from shared.models import TenantModel, UUIDModel


class Plan(UUIDModel):
    code = models.SlugField(unique=True)
    name = models.CharField(max_length=60)
    price_monthly = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    entitlements = models.JSONField(default=dict)  # {"emails":, "enrichment_usd":, "ai_tokens":, "mailboxes":, "members":}
    active = models.BooleanField(default=True)

    class Meta:
        db_table = "plan"
        ordering = ["price_monthly"]


class WorkspaceEntitlement(TenantModel):
    plan = models.ForeignKey(Plan, on_delete=models.PROTECT)
    limits = models.JSONField(default=dict)
    starts_at = models.DateTimeField(default=timezone.now)
    ends_at = models.DateTimeField(null=True)

    class Meta(TenantModel.Meta):
        db_table = "workspace_entitlement"
        constraints = [models.UniqueConstraint(fields=["workspace"], condition=models.Q(ends_at=None),
                                               name="uq_current_entitlement")]


class UsageLedgerEntry(TenantModel):
    """Append-only, idempotent."""
    meter = models.CharField(max_length=20)  # emails|enrichment_usd|ai_tokens
    quantity = models.DecimalField(max_digits=18, decimal_places=4)
    source_type = models.CharField(max_length=30)
    source_id = models.CharField(max_length=64, blank=True)
    idempotency_key = models.CharField(max_length=160)

    class Meta(TenantModel.Meta):
        db_table = "usage_ledger_entry"
        constraints = [
            models.UniqueConstraint(fields=["workspace", "idempotency_key"], name="uq_usage_idem"),
            models.CheckConstraint(condition=models.Q(quantity__gte=0), name="ck_usage_positive"),
        ]
        indexes = [models.Index(fields=["workspace", "meter", "created_at"])]


class CheckoutSession(TenantModel):
    """Sandbox only (FR-BIL-02): no card data is collected and nothing is charged."""
    plan = models.ForeignKey(Plan, on_delete=models.PROTECT)
    status = models.CharField(max_length=10, default="open")  # open|completed|cancelled
    idempotency_key = models.CharField(max_length=80)
    created_by = models.ForeignKey("accounts.User", null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta(TenantModel.Meta):
        db_table = "checkout_session"
        constraints = [models.UniqueConstraint(fields=["workspace", "idempotency_key"], name="uq_checkout_idem")]
