from rest_framework import serializers

from . import services
from .models import Mailbox, SendingDomain


class MailboxSerializer(serializers.ModelSerializer):
    todays_cap = serializers.SerializerMethodField()
    domain_authenticated = serializers.SerializerMethodField()

    class Meta:
        model = Mailbox
        fields = ["id", "provider", "email", "sender_name", "daily_limit", "warmup_enabled", "warmup_start",
                  "warmup_step", "warmup_started_at", "sending_window", "status", "pause_reason", "health_score",
                  "throttle_factor", "todays_cap", "domain_authenticated", "last_synced_at", "created_at"]

    def get_todays_cap(self, obj) -> int:
        return services.effective_cap(obj)

    def get_domain_authenticated(self, obj) -> bool | None:
        return services.domain_authenticated(self.context["request"].workspace, obj.email)


class MailboxUpdate(serializers.Serializer):
    sender_name = serializers.CharField(max_length=120, required=False, allow_blank=True)
    daily_limit = serializers.IntegerField(min_value=1, max_value=100000, required=False)
    warmup_enabled = serializers.BooleanField(required=False)
    warmup_start = serializers.IntegerField(min_value=1, max_value=500, required=False)
    warmup_step = serializers.IntegerField(min_value=0, max_value=100, required=False)
    sending_window = serializers.JSONField(required=False)


class SandboxIn(serializers.Serializer):
    email = serializers.EmailField()
    sender_name = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")


class SMTPIn(SandboxIn):
    password = serializers.CharField(max_length=500, trim_whitespace=False, write_only=True)
    host = serializers.CharField(max_length=253)
    port = serializers.IntegerField(default=587)
    username = serializers.CharField(max_length=254, required=False, allow_blank=True, default="")
    imap_host = serializers.CharField(max_length=253, required=False, allow_blank=True, default="")
    imap_port = serializers.IntegerField(default=993)


class DomainIn(serializers.Serializer):
    domain = serializers.CharField(max_length=253)
    dkim_selector = serializers.RegexField(r"^[A-Za-z0-9._-]{1,63}$", required=False, allow_blank=True, default="")


class DomainSerializer(serializers.ModelSerializer):
    class Meta:
        model = SendingDomain
        fields = ["id", "domain", "dkim_selector", "spf_status", "dkim_status", "dmarc_status", "records",
                  "last_checked_at"]
