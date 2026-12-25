from rest_framework import serializers

from .models import Activity, AutomationRule, Deal, Note, Pipeline, PipelineStage, Task


def person(user):
    return {"id": str(user.id), "name": user.full_name or user.email} if user else None


class StageSerializer(serializers.ModelSerializer):
    class Meta:
        model = PipelineStage
        fields = ["id", "name", "sort_order", "probability", "kind"]


class PipelineSerializer(serializers.ModelSerializer):
    stages = StageSerializer(many=True, read_only=True)

    class Meta:
        model = Pipeline
        fields = ["id", "name", "is_default", "stages"]


class StageIn(serializers.Serializer):
    name = serializers.CharField(max_length=80)
    probability = serializers.DecimalField(max_digits=5, decimal_places=2, min_value=0, max_value=100, default=0)
    kind = serializers.ChoiceField(["open", "won", "lost"], default="open")


class StagePatch(serializers.Serializer):
    name = serializers.CharField(max_length=80, required=False)
    probability = serializers.DecimalField(max_digits=5, decimal_places=2, min_value=0, max_value=100,
                                           required=False)
    kind = serializers.ChoiceField(["open", "won", "lost"], required=False)


class PipelineIn(serializers.Serializer):
    name = serializers.CharField(max_length=100)
    stages = StageIn(many=True, required=False, max_length=20)


class ReorderIn(serializers.Serializer):
    stage_ids = serializers.ListField(child=serializers.UUIDField(), max_length=50)


class DealSerializer(serializers.ModelSerializer):
    company = serializers.SerializerMethodField()
    stage = StageSerializer()
    owner = serializers.SerializerMethodField()
    contacts = serializers.SerializerMethodField()

    class Meta:
        model = Deal
        fields = ["id", "name", "value", "currency", "close_date", "company", "stage", "owner", "contacts",
                  "stage_changed_at", "created_at", "updated_at"]

    def get_company(self, deal):
        return {"id": str(deal.company_id), "name": deal.company.name}

    def get_owner(self, deal):
        return person(deal.owner)

    def get_contacts(self, deal):
        return [{"id": str(dc.contact_id),
                 "name": f"{dc.contact.first_name} {dc.contact.last_name}".strip() or dc.contact.email,
                 "email": dc.contact.email} for dc in deal.deal_contacts.all()]


class DealIn(serializers.Serializer):
    company_id = serializers.UUIDField()
    name = serializers.CharField(max_length=160)
    value = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=0, default=0)
    currency = serializers.RegexField(r"^[A-Z]{3}$", default="USD")
    contact_ids = serializers.ListField(child=serializers.UUIDField(), min_length=1, max_length=50)
    stage_id = serializers.UUIDField(required=False)
    owner_id = serializers.UUIDField(required=False)
    close_date = serializers.DateField(required=False, allow_null=True)


class DealPatch(serializers.Serializer):
    name = serializers.CharField(max_length=160, required=False)
    value = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=0, required=False)
    currency = serializers.RegexField(r"^[A-Z]{3}$", required=False)
    contact_ids = serializers.ListField(child=serializers.UUIDField(), min_length=1, max_length=50,
                                        required=False)
    owner_id = serializers.UUIDField(required=False, allow_null=True)
    close_date = serializers.DateField(required=False, allow_null=True)


class DealMergeIn(serializers.Serializer):
    duplicate_ids = serializers.ListField(child=serializers.UUIDField(), min_length=1, max_length=20)


class DealStageIn(serializers.Serializer):
    stage_id = serializers.UUIDField()
    reason = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")
    source = serializers.ChoiceField(["manual", "board", "reply", "integration", "strategist"], default="manual")
    expected_stage_id = serializers.UUIDField(required=False)


class DealFilters(serializers.Serializer):
    pipeline_id = serializers.UUIDField(required=False)
    stage_id = serializers.UUIDField(required=False)
    owner_id = serializers.UUIDField(required=False)
    company_id = serializers.UUIDField(required=False)
    contact_id = serializers.UUIDField(required=False)
    close_from = serializers.DateField(required=False)
    close_to = serializers.DateField(required=False)
    q = serializers.CharField(required=False, max_length=100)
    ordering = serializers.ChoiceField(["value", "-value", "close_date", "-close_date", "name", "-name",
                                        "created_at", "-created_at"], default="-created_at")


class TaskSerializer(serializers.ModelSerializer):
    assignee = serializers.SerializerMethodField()
    contact_id = serializers.UUIDField(allow_null=True)
    deal_id = serializers.UUIDField(allow_null=True)

    class Meta:
        model = Task
        fields = ["id", "title", "kind", "status", "due_at", "notes", "assignee", "contact_id", "deal_id",
                  "completed_at", "created_at"]

    def get_assignee(self, task):
        return person(task.assignee)


class TaskIn(serializers.Serializer):
    title = serializers.CharField(max_length=200)
    kind = serializers.ChoiceField(["todo", "linkedin", "call"], default="todo")
    contact_id = serializers.UUIDField(required=False, allow_null=True)
    deal_id = serializers.UUIDField(required=False, allow_null=True)
    assignee_id = serializers.UUIDField(required=False)
    due_at = serializers.DateTimeField()
    notes = serializers.CharField(max_length=4000, required=False, allow_blank=True, default="")


class TaskPatch(serializers.Serializer):
    title = serializers.CharField(max_length=200, required=False)
    assignee_id = serializers.UUIDField(required=False)
    due_at = serializers.DateTimeField(required=False)
    notes = serializers.CharField(max_length=4000, required=False, allow_blank=True)
    status = serializers.ChoiceField(["open", "done", "cancelled"], required=False)


class CompleteIn(serializers.Serializer):
    note = serializers.CharField(max_length=2000, required=False, allow_blank=True, default="")


class EntityRef(serializers.Serializer):
    entity_type = serializers.ChoiceField(["contact", "company", "deal"])
    entity_id = serializers.UUIDField()


class NoteIn(EntityRef):
    body = serializers.CharField(max_length=10000)


class NoteBody(serializers.Serializer):
    body = serializers.CharField(max_length=10000)


class NoteSerializer(serializers.ModelSerializer):
    author = serializers.SerializerMethodField()

    class Meta:
        model = Note
        fields = ["id", "entity_type", "entity_id", "body", "author", "created_at"]

    def get_author(self, note):
        return person(note.author)


class ActivitySerializer(serializers.ModelSerializer):
    actor = serializers.SerializerMethodField()

    class Meta:
        model = Activity
        fields = ["id", "entity_type", "entity_id", "activity_type", "summary", "payload", "actor", "occurred_at"]

    def get_actor(self, row):
        return person(row.actor)


class ActionSpec(serializers.Serializer):
    type = serializers.ChoiceField(["create_task", "notify", "set_lead_status"])
    title = serializers.CharField(max_length=200, required=False)
    due_in_days = serializers.IntegerField(min_value=0, max_value=365, required=False)
    assignee_id = serializers.UUIDField(required=False, allow_null=True)
    message = serializers.CharField(max_length=200, required=False)
    user_id = serializers.UUIDField(required=False, allow_null=True)
    status = serializers.CharField(max_length=10, required=False)


class ConditionSpec(serializers.Serializer):
    labels = serializers.ListField(child=serializers.CharField(max_length=20), required=False, max_length=8)
    stage_id = serializers.UUIDField(required=False, allow_null=True)


class RuleIn(serializers.Serializer):
    name = serializers.CharField(max_length=100)
    trigger = serializers.ChoiceField(["reply_received", "deal_stage_changed", "lead_created"])
    conditions = ConditionSpec(required=False)
    actions = ActionSpec(many=True, min_length=1, max_length=3)
    enabled = serializers.BooleanField(required=False)


class RuleSerializer(serializers.ModelSerializer):
    class Meta:
        model = AutomationRule
        fields = ["id", "name", "trigger", "conditions", "actions", "enabled", "run_count", "last_run_at",
                  "last_error", "created_at"]
