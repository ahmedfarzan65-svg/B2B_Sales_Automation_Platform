from django.db import models
from django.utils import timezone

from shared.models import TenantModel, UUIDModel


LEAD_STATUSES = ("new", "contacted", "replied", "won", "lost", "suppressed")


class Lead(TenantModel):
    company = models.ForeignKey("companies.Company", null=True, blank=True, on_delete=models.SET_NULL,
                                related_name="+")
    contact = models.ForeignKey("contacts.Contact", null=True, blank=True, on_delete=models.CASCADE,
                                related_name="leads")
    icp_version = models.ForeignKey("icp.ICPVersion", null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="+")
    owner = models.ForeignKey("accounts.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    status = models.CharField(max_length=10, default="new", choices=[(s, s) for s in LEAD_STATUSES])
    fit_score = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    engagement_score = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    score = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    tags = models.JSONField(default=list, blank=True)
    source = models.CharField(max_length=30, default="manual")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta(TenantModel.Meta):
        db_table = "lead"
        constraints = [
            models.UniqueConstraint(fields=["workspace", "contact"], condition=models.Q(contact__isnull=False),
                                    name="uq_lead_contact"),
            models.CheckConstraint(condition=models.Q(fit_score__gte=0, fit_score__lte=100), name="ck_lead_fit"),
            models.CheckConstraint(condition=models.Q(status__in=LEAD_STATUSES), name="ck_lead_status"),
        ]
        indexes = [models.Index(fields=["workspace", "status", "-score"]),
                   models.Index(fields=["workspace", "-created_at"])]


class ImportPreview(TenantModel):
    created_by = models.ForeignKey("accounts.User", on_delete=models.CASCADE, related_name="+")
    filename = models.CharField(max_length=200)
    mapping = models.JSONField(default=dict)
    valid_rows = models.JSONField(default=list)
    errors = models.JSONField(default=list)
    total_rows = models.PositiveIntegerField(default=0)
    duplicate_rows = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=10, default="preview")  # preview|committed|expired
    expires_at = models.DateTimeField()
    result = models.JSONField(default=dict)

    class Meta(TenantModel.Meta):
        db_table = "import_preview"
