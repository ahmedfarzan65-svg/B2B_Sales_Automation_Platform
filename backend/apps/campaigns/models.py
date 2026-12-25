from django.db import models
from django.utils import timezone

from shared.models import TenantModel, UUIDModel


class MessageTemplate(TenantModel):
    name = models.CharField(max_length=140)
    subject = models.CharField(max_length=200)
    body = models.TextField()
    variant = models.CharField(max_length=20, default="manual")  # manual|ai_grounded|ai_ungrounded
    claims = models.JSONField(default=list, blank=True)  # [{"claim":,"field":,"value":}]
    spam_score = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta(TenantModel.Meta):
        db_table = "message_template"


class Campaign(TenantModel):
    name = models.CharField(max_length=140)
    status = models.CharField(max_length=10, default="draft", choices=[
        (s, s) for s in ("draft", "scheduled", "running", "paused", "completed", "archived")])
    icp_version = models.ForeignKey("icp.ICPVersion", null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="+")
    audience_list = models.ForeignKey("lists.LeadList", null=True, blank=True, on_delete=models.PROTECT,
                                      related_name="+")
    mailbox_ids = models.JSONField(default=list, blank=True)  # rotation within the workspace
    send_window = models.JSONField(default=dict, blank=True)
    timezone = models.CharField(max_length=64, default="UTC")
    track_opens = models.BooleanField(default=False)
    track_clicks = models.BooleanField(default=False)
    cooldown_days = models.PositiveIntegerField(default=30)
    start_at = models.DateTimeField(null=True, blank=True)
    pause_reason = models.CharField(max_length=200, blank=True)
    created_by = models.ForeignKey("accounts.User", null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta(TenantModel.Meta):
        db_table = "campaign"


class Sequence(TenantModel):
    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE, related_name="sequences")
    version_no = models.PositiveIntegerField(default=1)
    # {"nodes":[{"id","type":"start|email|wait|condition|sms|linkedin_task|call_task|end","data":{},"position":{}}],
    #  "edges":[{"id","source","target","branch":"yes|no|null"}]}
    graph = models.JSONField(default=dict)
    status = models.CharField(max_length=8, default="draft")  # draft|active

    class Meta(TenantModel.Meta):
        db_table = "sequence"
        constraints = [models.UniqueConstraint(fields=["campaign", "version_no"], name="uq_sequence_version")]


class CampaignEnrollment(TenantModel):
    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE, related_name="enrollments")
    sequence = models.ForeignKey(Sequence, on_delete=models.CASCADE, related_name="+")
    lead = models.ForeignKey("leads.Lead", on_delete=models.CASCADE, related_name="+")
    status = models.CharField(max_length=14, default="active", choices=[
        (s, s) for s in ("active", "waiting", "completed", "replied", "unsubscribed", "bounced", "blocked",
                         "stopped")])
    current_node = models.CharField(max_length=40, default="start")
    next_step_at = models.DateTimeField(null=True)
    step_count = models.PositiveIntegerField(default=0)
    block_reason = models.CharField(max_length=80, blank=True)

    class Meta(TenantModel.Meta):
        db_table = "campaign_enrollment"
        constraints = [models.UniqueConstraint(fields=["campaign", "lead"], name="uq_enrollment")]
        indexes = [models.Index(fields=["workspace", "status", "next_step_at"])]
