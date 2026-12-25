from django.db import models
from django.utils import timezone

from shared.models import TenantModel, UUIDModel


class Mailbox(TenantModel):
    provider = models.CharField(max_length=10)  # google|microsoft|smtp|sandbox
    email = models.EmailField()
    sender_name = models.CharField(max_length=120, blank=True)
    daily_limit = models.PositiveIntegerField(default=30)
    warmup_enabled = models.BooleanField(default=True)
    warmup_start = models.PositiveIntegerField(default=10)
    warmup_step = models.PositiveIntegerField(default=5)
    warmup_started_at = models.DateTimeField(default=timezone.now)
    sending_window = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=12, default="active", choices=[
        (s, s) for s in ("active", "paused", "error", "disconnected")])
    pause_reason = models.CharField(max_length=200, blank=True)
    health_score = models.DecimalField(max_digits=5, decimal_places=2, default=100)
    throttle_factor = models.DecimalField(max_digits=3, decimal_places=2, default=1)
    smtp_config = models.JSONField(default=dict, blank=True)  # host, port, username, imap_host, imap_port
    health_reset_at = models.DateTimeField(null=True)  # health is measured after the last manual resume
    last_synced_at = models.DateTimeField(null=True)
    sync_cursor = models.CharField(max_length=200, blank=True)

    class Meta(TenantModel.Meta):
        db_table = "mailbox"
        constraints = [models.UniqueConstraint(fields=["workspace", "email"], name="uq_mailbox_email")]


class MailboxToken(TenantModel):
    mailbox = models.OneToOneField(Mailbox, on_delete=models.CASCADE, related_name="token")
    encrypted_access_token = models.BinaryField(null=True)
    encrypted_refresh_token = models.BinaryField(null=True)
    encrypted_password = models.BinaryField(null=True)
    expires_at = models.DateTimeField(null=True)
    scopes = models.JSONField(default=list)

    class Meta(TenantModel.Meta):
        db_table = "mailbox_token"


class SendingDomain(TenantModel):
    domain = models.CharField(max_length=253)
    dkim_selector = models.CharField(max_length=63, default="default")
    spf_status = models.CharField(max_length=8, default="unknown")  # pass|fail|unknown
    dkim_status = models.CharField(max_length=8, default="unknown")
    dmarc_status = models.CharField(max_length=8, default="unknown")
    records = models.JSONField(default=dict, blank=True)  # found + recommended
    last_checked_at = models.DateTimeField(null=True)
    blocklist = models.JSONField(default=dict, blank=True)  # {status, results:[{zone,target,status,codes}]}
    blocklist_checked_at = models.DateTimeField(null=True)

    class Meta(TenantModel.Meta):
        db_table = "sending_domain"
        constraints = [models.UniqueConstraint(fields=["workspace", "domain"], name="uq_sending_domain")]
