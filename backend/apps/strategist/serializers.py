from rest_framework import serializers

from apps.crm.serializers import person

from . import tools
from .models import AIActionLog, ApprovalRequest, KnowledgeDocument, StrategistRun
from .rag import MAX_BODY
from .services import TIERS


class RunSerializer(serializers.ModelSerializer):
    actor = serializers.SerializerMethodField()

    class Meta:
        model = StrategistRun
        fields = ["id", "goal", "trigger", "autonomy_tier", "status", "model_name", "summary", "suggestions",
                  "spend", "spend_cap", "data_cap", "actor", "created_at", "completed_at"]

    def get_actor(self, run):
        return person(run.actor)


class RunIn(serializers.Serializer):
    goal = serializers.CharField(max_length=1000)
    autonomy_tier = serializers.ChoiceField(TIERS, required=False)
    spend_cap = serializers.DecimalField(max_digits=8, decimal_places=4, min_value=0, required=False)
    data_cap = serializers.IntegerField(min_value=0, max_value=1000, required=False)


class ApprovalSerializer(serializers.ModelSerializer):
    reviewed_by = serializers.SerializerMethodField()
    run_id = serializers.UUIDField()
    goal = serializers.CharField(source="run.goal")

    class Meta:
        model = ApprovalRequest
        fields = ["id", "run_id", "goal", "action_type", "proposed_payload", "preview", "fingerprint", "status",
                  "comment", "reviewed_by", "reviewed_at", "created_at"]

    def get_reviewed_by(self, row):
        return person(row.reviewed_by)


class ApproveIn(serializers.Serializer):
    edited_payload = serializers.DictField(required=False, allow_null=True)
    comment = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")
    fingerprint = serializers.CharField(max_length=64, required=False)


class RejectIn(serializers.Serializer):
    comment = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")


class ActionSerializer(serializers.ModelSerializer):
    run_id = serializers.UUIDField()
    can_undo = serializers.SerializerMethodField()

    class Meta:
        model = AIActionLog
        fields = ["id", "run_id", "tool_name", "input", "output", "cost", "status", "can_undo", "undone_at",
                  "created_at"]

    def get_can_undo(self, row):
        tool = tools.REGISTRY.get(row.tool_name)
        return bool(tool and tool.undo and row.undo_ref and row.status == "ok" and not row.undone_at)


class SettingsIn(serializers.Serializer):
    autonomy_tier = serializers.ChoiceField(TIERS, required=False)
    autonomous_enabled = serializers.BooleanField(required=False)
    autonomous_actions = serializers.ListField(child=serializers.ChoiceField(tools.WRITE_TOOLS), required=False)
    per_run_spend_cap = serializers.FloatField(min_value=0, max_value=10, required=False)
    data_cap = serializers.IntegerField(min_value=0, max_value=1000, required=False)
    monthly_spend_cap = serializers.FloatField(min_value=0, max_value=500, required=False)


class DocumentSerializer(serializers.ModelSerializer):
    class Meta:
        model = KnowledgeDocument
        fields = ["id", "title", "body", "created_at"]


class DocumentIn(serializers.Serializer):
    title = serializers.CharField(max_length=160)
    body = serializers.CharField(max_length=MAX_BODY)


class RatingIn(serializers.Serializer):
    rating = serializers.IntegerField(min_value=1, max_value=5)
    comment = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")
