from django.db import models

from shared.models import UUIDModel


class PlatformStaffMembership(UUIDModel):
    """Separate authorisation realm from workspace roles."""
    user = models.OneToOneField("accounts.User", on_delete=models.CASCADE, related_name="staff")
    staff_role = models.CharField(max_length=10, choices=[("operator", "operator"), ("admin", "admin")])
    status = models.CharField(max_length=10, default="active")

    class Meta:
        db_table = "platform_staff_membership"


class FeatureFlag(UUIDModel):
    workspace = models.ForeignKey("tenancy.Workspace", on_delete=models.CASCADE, related_name="+")
    key = models.SlugField(max_length=60)
    enabled = models.BooleanField(default=False)

    class Meta:
        db_table = "feature_flag"
        constraints = [models.UniqueConstraint(fields=["workspace", "key"], name="uq_feature_flag")]


class PlatformSetting(models.Model):
    """e.g. key="kill_switch" value={"active": true, "reason": "..."}"""
    key = models.CharField(max_length=40, primary_key=True)
    value = models.JSONField(default=dict)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "platform_setting"


class JobAlert(UUIDModel):
    """Failed send/provider/strategist errors surfaced to the Admin Console (NFR-OBS-02)."""
    workspace = models.ForeignKey("tenancy.Workspace", null=True, on_delete=models.CASCADE, related_name="+")
    source = models.CharField(max_length=30)
    message = models.CharField(max_length=500)
    resolved_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "job_alert"
        ordering = ["-created_at"]
