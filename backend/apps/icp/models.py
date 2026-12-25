from django.db import models
from django.utils import timezone

from shared.models import TenantModel, UUIDModel


class ICP(TenantModel):
    name = models.CharField(max_length=140)
    source_type = models.CharField(max_length=12, default="manual")  # manual|website|description|seed
    status = models.CharField(max_length=10, default="draft",
                              choices=[(s, s) for s in ("draft", "active", "archived")])
    website_url = models.URLField(blank=True)
    description = models.TextField(blank=True)
    created_by = models.ForeignKey("accounts.User", null=True, on_delete=models.SET_NULL, related_name="+")
    current_version = models.PositiveIntegerField(default=0)
    personas = models.JSONField(default=list, blank=True)  # [{name, job_titles[], seniorities[], notes}]

    class Meta(TenantModel.Meta):
        db_table = "icp"


class ICPVersion(TenantModel):
    """Immutable once written; edits create a new version."""
    icp = models.ForeignKey(ICP, on_delete=models.CASCADE, related_name="versions")
    version_no = models.PositiveIntegerField()
    # {"industries":[],"employee_min":0,"employee_max":0,"geographies":[],"job_titles":[],"seniorities":[],
    #  "keywords":[],"negative_keywords":[],"revenue_bands":[],"tech_stack":[],"funding_stages":[]}
    attributes = models.JSONField(default=dict)
    rationale = models.JSONField(default=dict)  # per attribute: {"text":..., "confidence":0-1, "sources":[]}
    weights = models.JSONField(default=dict)
    model_name = models.CharField(max_length=80, blank=True)
    created_by = models.ForeignKey("accounts.User", null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta(TenantModel.Meta):
        db_table = "icp_version"
        constraints = [models.UniqueConstraint(fields=["icp", "version_no"], name="uq_icp_version")]


class ICPSource(TenantModel):
    icp = models.ForeignKey(ICP, on_delete=models.CASCADE, related_name="sources")
    source_url = models.URLField(max_length=500, blank=True)
    source_type = models.CharField(max_length=12)
    retrieved_at = models.DateTimeField(default=timezone.now)
    content_hash = models.CharField(max_length=64, blank=True)
    excerpt = models.TextField(blank=True)
    fetch_status = models.CharField(max_length=20, default="ok")

    class Meta(TenantModel.Meta):
        db_table = "icp_source"


class ICPJob(TenantModel):
    icp = models.ForeignKey(ICP, on_delete=models.CASCADE, related_name="jobs")
    status = models.CharField(max_length=10, default="queued",
                              choices=[(s, s) for s in ("queued", "running", "done", "failed")])
    request = models.JSONField(default=dict)
    result = models.JSONField(default=dict)  # draft attributes/rationale/warnings
    error = models.CharField(max_length=400, blank=True)

    class Meta(TenantModel.Meta):
        db_table = "icp_job"


class ICPSeedAccount(TenantModel):
    icp = models.ForeignKey(ICP, on_delete=models.CASCADE, related_name="seeds")
    company = models.ForeignKey("companies.Company", on_delete=models.CASCADE, related_name="+")

    class Meta(TenantModel.Meta):
        db_table = "icp_seed_account"
        constraints = [models.UniqueConstraint(fields=["icp", "company"], name="uq_icp_seed")]


class CompanyFitScore(TenantModel):
    company = models.ForeignKey("companies.Company", on_delete=models.CASCADE, related_name="fit_scores")
    icp_version = models.ForeignKey(ICPVersion, on_delete=models.CASCADE, related_name="+")
    score = models.DecimalField(max_digits=5, decimal_places=2)
    method = models.CharField(max_length=20, default="rules")  # rules|embedding
    contributions = models.JSONField(default=list)

    class Meta(TenantModel.Meta):
        db_table = "company_fit_score"
        constraints = [models.UniqueConstraint(fields=["company", "icp_version", "method"], name="uq_fit_score")]
