from django.db import models
from django.utils import timezone

from shared.models import TenantModel, UUIDModel


class Contact(TenantModel):
    company = models.ForeignKey("companies.Company", null=True, blank=True, on_delete=models.SET_NULL,
                                related_name="contacts")
    first_name = models.CharField(max_length=80, blank=True)
    last_name = models.CharField(max_length=80, blank=True)
    job_title = models.CharField(max_length=120, blank=True)
    seniority = models.CharField(max_length=40, blank=True)
    email = models.EmailField(null=True, blank=True)
    email_status = models.CharField(max_length=8, default="unknown",
                                    choices=[(s, s) for s in ("valid", "risky", "invalid", "unknown")])
    phone = models.CharField(max_length=32, blank=True)
    linkedin_url = models.URLField(max_length=300, blank=True)
    lawful_basis = models.CharField(max_length=30, blank=True)  # FR-CMP-05
    consent_source = models.CharField(max_length=200, blank=True)
    attributes = models.JSONField(default=dict, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta(TenantModel.Meta):
        db_table = "contact"
        constraints = [models.UniqueConstraint(fields=["workspace", "email"],
                                               condition=models.Q(email__isnull=False), name="uq_contact_email")]
        indexes = [models.Index(fields=["workspace", "company"]), models.Index(fields=["workspace", "-created_at"])]
