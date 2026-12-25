from rest_framework import serializers

from .models import REPLY_CLASSES, CannedReply


class ThreadRow(serializers.BaseSerializer):
    def to_representation(self, t):
        contact = t.contact
        return {
            "id": str(t.id), "subject": t.subject, "classification": t.classification or None,
            "confidence": float(t.confidence) if t.confidence is not None else None,
            "needs_review": t.needs_review, "unread": t.unread, "last_message_at": t.last_message_at,
            "snoozed_until": t.snoozed_until,
            "mailbox": {"id": str(t.mailbox_id), "email": t.mailbox.email},
            "contact": {"id": str(contact.id), "email": contact.email,
                        "name": f"{contact.first_name} {contact.last_name}".strip()} if contact else None,
            "campaign": {"id": str(t.campaign_id), "name": t.campaign.name} if t.campaign_id else None,
            "assignee": {"id": str(t.assignee_id), "name": t.assignee.full_name} if t.assignee_id else None,
        }


class CannedSerializer(serializers.ModelSerializer):
    class Meta:
        model = CannedReply
        fields = ["id", "name", "body", "created_at"]
        extra_kwargs = {"body": {"max_length": 5000}}


class ReplyIn(serializers.Serializer):
    body = serializers.CharField(max_length=10000)
    idempotency_key = serializers.RegexField(r"^[A-Za-z0-9_-]{1,64}$", required=False)


class AssignIn(serializers.Serializer):
    user_id = serializers.UUIDField(allow_null=True)


class ReviewIn(serializers.Serializer):
    label = serializers.ChoiceField(REPLY_CLASSES)


class SnoozeIn(serializers.Serializer):
    until = serializers.DateTimeField(allow_null=True)


class SimulateIn(serializers.Serializer):
    send_job_id = serializers.UUIDField()
    kind = serializers.ChoiceField(["reply", "hard_bounce", "soft_bounce", "complaint", "open", "click"])
    body = serializers.CharField(max_length=5000, required=False, allow_blank=True, default="")
