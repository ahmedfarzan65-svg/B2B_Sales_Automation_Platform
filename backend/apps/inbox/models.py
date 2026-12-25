from django.db import models
from django.utils import timezone

from shared.models import TenantModel, UUIDModel


REPLY_CLASSES = ("interested", "meeting_request", "question", "not_interested", "out_of_office",
                 "unsubscribe", "bounce_or_other")


class EmailThread(TenantModel):
    mailbox = models.ForeignKey("mailboxes.Mailbox", on_delete=models.CASCADE, related_name="+")
    contact = models.ForeignKey("contacts.Contact", null=True, on_delete=models.SET_NULL, related_name="+")
    campaign = models.ForeignKey("campaigns.Campaign", null=True, on_delete=models.SET_NULL, related_name="+")
    provider_thread_id = models.CharField(max_length=200)
    subject = models.CharField(max_length=300, blank=True)
    last_message_at = models.DateTimeField(default=timezone.now)
    assignee = models.ForeignKey("accounts.User", null=True, on_delete=models.SET_NULL, related_name="+")
    unread = models.BooleanField(default=True)
    classification = models.CharField(max_length=20, blank=True)
    confidence = models.DecimalField(max_digits=4, decimal_places=3, null=True)
    needs_review = models.BooleanField(default=False)
    snoozed_until = models.DateTimeField(null=True)

    class Meta(TenantModel.Meta):
        db_table = "email_thread"
        ordering = ["-last_message_at"]
        constraints = [models.UniqueConstraint(fields=["mailbox", "provider_thread_id"], name="uq_thread")]
        indexes = [models.Index(fields=["workspace", "-last_message_at"])]


class EmailMessage(TenantModel):
    thread = models.ForeignKey(EmailThread, on_delete=models.CASCADE, related_name="messages")
    direction = models.CharField(max_length=3)  # in|out
    message_id_header = models.CharField(max_length=250)
    in_reply_to = models.CharField(max_length=250, blank=True)
    references_header = models.TextField(blank=True)
    from_email = models.EmailField()
    to_emails = models.JSONField(default=list)
    subject = models.CharField(max_length=300, blank=True)
    body_text = models.TextField(blank=True)
    received_at = models.DateTimeField(default=timezone.now)

    class Meta(TenantModel.Meta):
        db_table = "email_message"
        ordering = ["received_at"]
        constraints = [models.UniqueConstraint(fields=["workspace", "message_id_header"], name="uq_message_id")]


class ReplyClassification(TenantModel):
    message = models.ForeignKey(EmailMessage, on_delete=models.CASCADE, related_name="+")
    label = models.CharField(max_length=20)
    confidence = models.DecimalField(max_digits=4, decimal_places=3)
    model_name = models.CharField(max_length=80)
    reviewed_by = models.ForeignKey("accounts.User", null=True, on_delete=models.SET_NULL, related_name="+")
    reviewed_label = models.CharField(max_length=20, blank=True)

    class Meta(TenantModel.Meta):
        db_table = "reply_classification"


class CannedReply(TenantModel):
    name = models.CharField(max_length=80)
    body = models.TextField()

    class Meta(TenantModel.Meta):
        db_table = "canned_reply"
