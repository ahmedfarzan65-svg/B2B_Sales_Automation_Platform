from django.db import models
from django.utils import timezone

from shared.models import TenantModel, UUIDModel


class DashboardLayout(TenantModel):
    user = models.ForeignKey("accounts.User", on_delete=models.CASCADE, related_name="+")
    widgets = models.JSONField(default=list)

    class Meta(TenantModel.Meta):
        db_table = "dashboard_layout"
        constraints = [models.UniqueConstraint(fields=["workspace", "user"], name="uq_dashboard_layout")]
