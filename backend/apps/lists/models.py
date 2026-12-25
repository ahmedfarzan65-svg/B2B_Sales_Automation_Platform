from django.db import models
from django.utils import timezone

from shared.models import TenantModel, UUIDModel


class LeadList(TenantModel):
    name = models.CharField(max_length=120)
    list_type = models.CharField(max_length=8, default="static", choices=[("static", "static"), ("dynamic", "dynamic")])
    filter_definition = models.JSONField(default=dict, blank=True)  # {status:[],min_score:,industry:,tags:[],q:}
    flagged_purchased = models.BooleanField(default=False)  # FR-CMP-08
    created_by = models.ForeignKey("accounts.User", null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta(TenantModel.Meta):
        db_table = "lead_list"
        constraints = [models.UniqueConstraint(fields=["workspace", "name"], name="uq_list_name")]


class LeadListItem(TenantModel):
    lead_list = models.ForeignKey(LeadList, on_delete=models.CASCADE, related_name="items")
    lead = models.ForeignKey("leads.Lead", on_delete=models.CASCADE, related_name="+")

    class Meta(TenantModel.Meta):
        db_table = "lead_list_item"
        constraints = [models.UniqueConstraint(fields=["lead_list", "lead"], name="uq_list_item")]
