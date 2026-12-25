from django.db import models
from django.utils import timezone

from shared.models import TenantModel, UUIDModel


class ProviderCredential(TenantModel):
    """BYO keys for data, LLM and SMS providers. The secret is never serialised."""
    provider = models.CharField(max_length=40)  # apollo|hunter|pdl|anthropic|openai|twilio
    label = models.CharField(max_length=80, blank=True)
    encrypted_secret = models.BinaryField()
    masked_suffix = models.CharField(max_length=12)
    config = models.JSONField(default=dict, blank=True)  # non-secret, e.g. twilio account_sid / from number
    status = models.CharField(max_length=10, default="active")
    created_by = models.ForeignKey("accounts.User", null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta(TenantModel.Meta):
        db_table = "provider_credential"
        constraints = [models.UniqueConstraint(fields=["workspace", "provider"],
                                               condition=models.Q(status="active"), name="uq_active_credential")]


class EnrichmentEstimate(TenantModel):
    request = models.JSONField(default=dict)
    lead_ids = models.JSONField(default=list)
    estimated_cost = models.DecimalField(max_digits=12, decimal_places=4)
    cache_hits = models.PositiveIntegerField(default=0)
    expires_at = models.DateTimeField()

    class Meta(TenantModel.Meta):
        db_table = "enrichment_estimate"


class EnrichmentRun(TenantModel):
    created_by = models.ForeignKey("accounts.User", null=True, on_delete=models.SET_NULL, related_name="+")
    status = models.CharField(max_length=14, default="queued", choices=[
        (s, s) for s in ("queued", "running", "completed", "partial", "cancelled", "budget_stopped", "failed")])
    fields = models.JSONField(default=list)
    lead_ids = models.JSONField(default=list)
    provider_mode = models.CharField(max_length=20, default="hit_rate_per_cost")  # fixed|random|hit_rate_per_cost
    provider_order = models.JSONField(default=list)
    random_seed = models.PositiveIntegerField(default=0)
    budget_cap = models.DecimalField(max_digits=12, decimal_places=4)
    estimated_cost = models.DecimalField(max_digits=12, decimal_places=4, default=0)
    actual_cost = models.DecimalField(max_digits=12, decimal_places=4, default=0)
    processed = models.PositiveIntegerField(default=0)
    total = models.PositiveIntegerField(default=0)
    started_at = models.DateTimeField(null=True)
    completed_at = models.DateTimeField(null=True)

    class Meta(TenantModel.Meta):
        db_table = "enrichment_run"


class EnrichmentResult(TenantModel):
    run = models.ForeignKey(EnrichmentRun, on_delete=models.CASCADE, related_name="results")
    lead = models.ForeignKey("leads.Lead", null=True, on_delete=models.SET_NULL, related_name="+")
    provider = models.CharField(max_length=40)
    result = models.JSONField(default=dict)
    status = models.CharField(max_length=10)  # hit|miss|error|cached
    cost = models.DecimalField(max_digits=10, decimal_places=4, default=0)
    error = models.CharField(max_length=300, blank=True)

    class Meta(TenantModel.Meta):
        db_table = "enrichment_result"


class EnrichmentCache(TenantModel):
    provider = models.CharField(max_length=40)
    key_hash = models.CharField(max_length=64)
    data = models.JSONField(default=dict)
    retrieved_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField()

    class Meta(TenantModel.Meta):
        db_table = "enrichment_cache"
        constraints = [models.UniqueConstraint(fields=["workspace", "provider", "key_hash"], name="uq_enrich_cache")]


class ProviderStat(TenantModel):
    """Observed hit rate and cost, drives FR-ENR-03 ordering."""
    provider = models.CharField(max_length=40)
    field_name = models.CharField(max_length=40)
    attempts = models.PositiveIntegerField(default=0)
    hits = models.PositiveIntegerField(default=0)
    spend = models.DecimalField(max_digits=12, decimal_places=4, default=0)

    class Meta(TenantModel.Meta):
        db_table = "provider_stat"
        constraints = [models.UniqueConstraint(fields=["workspace", "provider", "field_name"], name="uq_provider_stat")]


class EnrichmentColumn(TenantModel):
    """Grid columns beyond provider fields: formula | ai | http | lookup (S1)."""
    name = models.CharField(max_length=80)
    kind = models.CharField(max_length=8)
    config = models.JSONField(default=dict)

    class Meta(TenantModel.Meta):
        db_table = "enrichment_column"
