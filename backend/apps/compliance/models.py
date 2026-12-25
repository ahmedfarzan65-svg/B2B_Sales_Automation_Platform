from django.db import models
from django.utils import timezone

from shared.models import TenantModel, UUIDModel


class SuppressionEntry(UUIDModel):
    """workspace = NULL means platform-wide."""
    workspace = models.ForeignKey("tenancy.Workspace", null=True, on_delete=models.CASCADE, related_name="+")
    email = models.EmailField()
    reason = models.CharField(max_length=14)  # unsubscribe|bounce|complaint|manual|dsar|import
    source = models.CharField(max_length=80, blank=True)

    class Meta:
        db_table = "suppression_entry"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["workspace", "email"], condition=models.Q(workspace__isnull=False),
                                    name="uq_suppression_ws"),
            models.UniqueConstraint(fields=["email"], condition=models.Q(workspace__isnull=True),
                                    name="uq_suppression_global"),
        ]


class DataSubjectRequest(TenantModel):
    contact_email = models.EmailField()
    kind = models.CharField(max_length=8)  # export|delete
    status = models.CharField(max_length=10, default="pending")  # pending|completed|rejected
    result = models.JSONField(null=True)
    requested_by = models.ForeignKey("accounts.User", null=True, on_delete=models.SET_NULL, related_name="+")
    completed_at = models.DateTimeField(null=True)

    class Meta(TenantModel.Meta):
        db_table = "data_subject_request"


class AbuseFlag(TenantModel):
    kind = models.CharField(max_length=30)
    detail = models.JSONField(default=dict)
    status = models.CharField(max_length=10, default="open")  # open|cleared|actioned

    class Meta(TenantModel.Meta):
        db_table = "abuse_flag"


class GlobalDomainBlock(UUIDModel):
    domain = models.CharField(max_length=253, unique=True)
    reason = models.CharField(max_length=200, blank=True)

    class Meta:
        db_table = "global_domain_block"
