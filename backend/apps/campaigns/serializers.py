import zoneinfo

from rest_framework import serializers

from shared.serializers import WorkspaceModelSerializer
from shared.windows import validate_window

from . import content, services
from .models import Campaign, CampaignEnrollment, MessageTemplate


class TemplateSerializer(serializers.ModelSerializer):
    class Meta:
        model = MessageTemplate
        fields = ["id", "name", "subject", "body", "variant", "claims", "spam_score", "created_at", "updated_at"]
        read_only_fields = ["spam_score"]
        extra_kwargs = {"body": {"max_length": 10000},
                        "variant": {"required": False}}

    def validate_variant(self, value):
        if value not in ("manual", "ai_grounded", "ai_ungrounded"):
            raise serializers.ValidationError("Unknown variant.")
        return value

    def validate(self, attrs):
        subject = attrs.get("subject", getattr(self.instance, "subject", ""))
        body = attrs.get("body", getattr(self.instance, "body", ""))
        unknown = content.unknown_fields(subject, body)
        if unknown:
            raise serializers.ValidationError({"body": f"Unknown merge fields: {', '.join(unknown)}"})
        attrs["spam_score"] = content.spam_score(subject, body)[0]
        return attrs


class CampaignSerializer(WorkspaceModelSerializer):
    graph = serializers.JSONField(required=False, write_only=True)
    steps = serializers.ListField(child=serializers.DictField(), required=False, write_only=True, max_length=50)
    mailbox_ids = serializers.ListField(child=serializers.UUIDField(), required=False, max_length=50)

    class Meta:
        model = Campaign
        fields = ["id", "name", "status", "icp_version", "audience_list", "mailbox_ids", "send_window", "timezone",
                  "track_opens", "track_clicks", "cooldown_days", "start_at", "pause_reason", "graph", "steps",
                  "created_at"]
        read_only_fields = ["status", "pause_reason"]
        extra_kwargs = {"cooldown_days": {"min_value": 0, "max_value": 365}}

    def validate_send_window(self, value):
        return validate_window(value)

    def validate_timezone(self, value):
        if value not in zoneinfo.available_timezones():
            raise serializers.ValidationError("Unknown timezone.")
        return value

    def to_representation(self, obj):
        data = super().to_representation(obj)
        data["mailbox_ids"] = obj.mailbox_ids
        if self.context.get("detail"):
            sequence = services.sequence_of(obj)
            data["graph"] = sequence.graph if sequence else {"nodes": [], "edges": []}
            data["sequence_version"] = sequence.version_no if sequence else 0
            data["enrollment_counts"] = services.enrollment_counts(self.context["request"].workspace, obj)
        return data


class EnrollmentList(serializers.ListSerializer):
    """Loads the page's recipients in one query instead of one per row."""

    def to_representation(self, data):
        from apps.leads import services as leads

        rows = list(data)
        workspace = self.context["request"].workspace
        self.child.recipients = {lead.id: lead.contact for lead in
                                 leads.get_many(workspace, [row.lead_id for row in rows])}
        return super().to_representation(rows)


class EnrollmentRow(serializers.ModelSerializer):
    lead_name = serializers.SerializerMethodField()

    class Meta:
        model = CampaignEnrollment
        list_serializer_class = EnrollmentList
        fields = ["id", "lead", "lead_name", "status", "current_node", "next_step_at", "step_count",
                  "block_reason", "created_at"]

    def get_lead_name(self, row):
        contact = getattr(self, "recipients", {}).get(row.lead_id)
        if contact is None:
            return ""
        return f"{contact.first_name} {contact.last_name}".strip() or contact.email or ""


class ScheduleIn(serializers.Serializer):
    mailbox_ids = serializers.ListField(child=serializers.UUIDField(), required=False)
    start_at = serializers.DateTimeField(required=False)
    send_window_id = serializers.CharField(required=False, allow_blank=True)  # accepted for E.6 clients
    dry_run = serializers.BooleanField(default=False)


class TestSendIn(serializers.Serializer):
    mailbox_id = serializers.UUIDField()
    recipients = serializers.ListField(child=serializers.EmailField(), min_length=1, max_length=5)
    subject = serializers.CharField(max_length=300)
    body = serializers.CharField(max_length=10000)
    contact_id = serializers.UUIDField(required=False)


class PreviewIn(serializers.Serializer):
    subject = serializers.CharField(max_length=300, allow_blank=True, default="")
    body = serializers.CharField(max_length=10000)
    contact_id = serializers.UUIDField(required=False)
    lead_id = serializers.UUIDField(required=False)


class DraftIn(serializers.Serializer):
    contact_id = serializers.UUIDField(required=False)
    lead_id = serializers.UUIDField(required=False)
    goal = serializers.CharField(max_length=200)
    offer = serializers.CharField(max_length=600, required=False, allow_blank=True, default="")
    variant = serializers.ChoiceField(["grounded", "ungrounded"], default="grounded")
    save_as = serializers.CharField(max_length=140, required=False, allow_blank=True, default="")
