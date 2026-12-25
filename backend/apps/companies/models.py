from django.db import models
from django.utils import timezone

from shared.models import TenantModel, UUIDModel


class Company(TenantModel):
    name = models.CharField(max_length=200)
    normalized_domain = models.CharField(max_length=253, null=True, blank=True)
    website_url = models.URLField(max_length=500, blank=True)
    industry = models.CharField(max_length=100, blank=True)
    employee_count = models.PositiveIntegerField(null=True, blank=True)
    revenue_band = models.CharField(max_length=40, blank=True)
    geography = models.CharField(max_length=100, blank=True)
    description = models.TextField(blank=True)
    attributes = models.JSONField(default=dict, blank=True)  # tech_stack, funding_stage, custom fields
    embedding = models.JSONField(null=True, blank=True)
    embedding_model = models.CharField(max_length=60, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta(TenantModel.Meta):
        db_table = "company"
        constraints = [models.UniqueConstraint(fields=["workspace", "normalized_domain"],
                                               condition=models.Q(normalized_domain__isnull=False),
                                               name="uq_company_workspace_domain")]
        indexes = [models.Index(fields=["workspace", "name"]), models.Index(fields=["workspace", "-created_at"])]


class FieldProvenance(TenantModel):
    entity_type = models.CharField(max_length=12)  # company|contact
    entity_id = models.UUIDField()
    field_name = models.CharField(max_length=60)
    provider = models.CharField(max_length=40)
    source_url = models.URLField(max_length=500, blank=True)
    value_hash = models.CharField(max_length=64, blank=True)
    confidence = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    retrieved_at = models.DateTimeField(default=timezone.now)

    class Meta(TenantModel.Meta):
        db_table = "field_provenance"
        indexes = [models.Index(fields=["workspace", "entity_type", "entity_id"])]


class CustomFieldDefinition(TenantModel):
    entity_type = models.CharField(max_length=12)
    key = models.SlugField(max_length=40)
    label = models.CharField(max_length=80)
    field_type = models.CharField(max_length=10, default="text")  # text|number|date|bool

    class Meta(TenantModel.Meta):
        db_table = "custom_field_definition"
        constraints = [models.UniqueConstraint(fields=["workspace", "entity_type", "key"], name="uq_custom_field")]
