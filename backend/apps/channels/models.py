from django.db import models
from django.utils import timezone

from shared.models import TenantModel, UUIDModel


CHANNELS = ("email", "sms", "linkedin", "call")


class ContactChannelConsent(TenantModel):
    contact = models.ForeignKey("contacts.Contact", on_delete=models.CASCADE, related_name="consents")
    channel = models.CharField(max_length=8, choices=[(c, c) for c in CHANNELS])
    consent_status = models.CharField(max_length=10)  # granted|denied|revoked
    source = models.CharField(max_length=200, blank=True)
    captured_at = models.DateTimeField(default=timezone.now)
    revoked_at = models.DateTimeField(null=True)

    class Meta(TenantModel.Meta):
        db_table = "contact_channel_consent"
        constraints = [models.UniqueConstraint(fields=["contact", "channel"], name="uq_consent")]


class SMSMessage(TenantModel):
    contact = models.ForeignKey("contacts.Contact", on_delete=models.CASCADE, related_name="+")
    direction = models.CharField(max_length=3, default="out")
    body = models.CharField(max_length=1600)
    status = models.CharField(max_length=10, default="queued")  # queued|sent|failed|blocked|received
    block_reason = models.CharField(max_length=80, blank=True)
    provider_sid = models.CharField(max_length=80, blank=True)
    idempotency_key = models.CharField(max_length=160)
    locked_at = models.DateTimeField(null=True)
    send_after = models.DateTimeField(default=timezone.now)

    class Meta(TenantModel.Meta):
        db_table = "sms_message"
        constraints = [models.UniqueConstraint(fields=["workspace", "idempotency_key"], name="uq_sms_idem")]
