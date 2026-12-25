from django.db import models
from django.utils import timezone

from shared.models import TenantModel, UUIDModel


class SendJob(TenantModel):
    campaign = models.ForeignKey("campaigns.Campaign", null=True, on_delete=models.SET_NULL, related_name="+")
    enrollment = models.ForeignKey("campaigns.CampaignEnrollment", null=True, on_delete=models.SET_NULL,
                                   related_name="+")
    mailbox = models.ForeignKey("mailboxes.Mailbox", on_delete=models.PROTECT, related_name="+")
    contact = models.ForeignKey("contacts.Contact", null=True, on_delete=models.SET_NULL, related_name="+")
    template = models.ForeignKey("campaigns.MessageTemplate", null=True, on_delete=models.SET_NULL,
                                 related_name="+")
    node_id = models.CharField(max_length=40, blank=True)
    variant = models.CharField(max_length=20, blank=True)  # FR-SEQ-08
    to_email = models.EmailField()
    subject = models.CharField(max_length=300)
    body = models.TextField()
    idempotency_key = models.CharField(max_length=160)
    message_id = models.CharField(max_length=200)
    in_reply_to = models.CharField(max_length=200, blank=True)
    scheduled_at = models.DateTimeField()
    # pending -> sending -> sent | blocked | failed | cancelled. "uncertain" = crashed mid-send: never auto-resent.
    status = models.CharField(max_length=10, default="pending", choices=[
        (s, s) for s in ("pending", "sending", "sent", "blocked", "failed", "cancelled", "uncertain")])
    block_reason = models.CharField(max_length=80, blank=True)
    attempts = models.PositiveIntegerField(default=0)
    locked_at = models.DateTimeField(null=True)
    sent_at = models.DateTimeField(null=True)

    class Meta(TenantModel.Meta):
        db_table = "send_job"
        constraints = [models.UniqueConstraint(fields=["workspace", "idempotency_key"], name="uq_send_idempotency")]
        indexes = [models.Index(fields=["workspace", "status", "scheduled_at"]),
                   models.Index(fields=["workspace", "mailbox", "sent_at"]),
                   models.Index(fields=["workspace", "message_id"]),
                   models.Index(fields=["workspace", "mailbox", "locked_at"])]


class SendAttempt(TenantModel):
    send_job = models.ForeignKey(SendJob, on_delete=models.CASCADE, related_name="attempt_log")
    attempt_no = models.PositiveIntegerField()
    result = models.CharField(max_length=10)
    provider_message_id = models.CharField(max_length=200, blank=True)
    error_code = models.CharField(max_length=200, blank=True)

    class Meta(TenantModel.Meta):
        db_table = "send_attempt"
        constraints = [models.UniqueConstraint(fields=["send_job", "attempt_no"], name="uq_send_attempt")]


class DeliveryEvent(TenantModel):
    """Append-only."""
    send_job = models.ForeignKey(SendJob, on_delete=models.CASCADE, related_name="events")
    kind = models.CharField(max_length=14)  # delivered|soft_bounce|hard_bounce|complaint|open|click|reply|unsubscribe
    detail = models.JSONField(default=dict)

    class Meta(TenantModel.Meta):
        db_table = "delivery_event"
        indexes = [models.Index(fields=["workspace", "kind", "created_at"])]


class SuppressionDecision(TenantModel):
    send_job = models.ForeignKey(SendJob, on_delete=models.CASCADE, related_name="+")
    allowed = models.BooleanField()
    reason = models.CharField(max_length=80, blank=True)

    class Meta(TenantModel.Meta):
        db_table = "suppression_decision"
