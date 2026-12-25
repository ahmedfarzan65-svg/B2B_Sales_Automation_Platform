from django.db import models
from django.utils import timezone

from shared.models import TenantModel, UUIDModel


class StrategistRun(TenantModel):
    actor = models.ForeignKey("accounts.User", null=True, on_delete=models.SET_NULL, related_name="+")
    goal = models.CharField(max_length=1000)
    trigger = models.CharField(max_length=12, default="goal")  # goal|weekly_audit|anomaly
    autonomy_tier = models.CharField(max_length=12, choices=[(s, s) for s in ("advisor", "supervised",
                                                                                "autonomous")])
    spend_cap = models.DecimalField(max_digits=12, decimal_places=4, default=2)
    data_cap = models.PositiveIntegerField(default=200)
    spend = models.DecimalField(max_digits=12, decimal_places=4, default=0)
    status = models.CharField(max_length=10, default="queued")  # queued|running|completed|failed|cancelled
    model_name = models.CharField(max_length=80, blank=True)
    summary = models.TextField(blank=True)
    suggestions = models.JSONField(default=list, blank=True)
    completed_at = models.DateTimeField(null=True)

    class Meta(TenantModel.Meta):
        db_table = "strategist_run"


class ApprovalRequest(TenantModel):
    run = models.ForeignKey(StrategistRun, on_delete=models.CASCADE, related_name="approvals")
    action_type = models.CharField(max_length=60)
    proposed_payload = models.JSONField(default=dict)
    preview = models.JSONField(default=dict)  # {"before":..., "after":...}
    fingerprint = models.CharField(max_length=64)
    status = models.CharField(max_length=10, default="pending", choices=[
        (s, s) for s in ("pending", "approved", "rejected", "executed", "failed", "expired")])
    reviewed_by = models.ForeignKey("accounts.User", null=True, on_delete=models.SET_NULL, related_name="+")
    reviewed_at = models.DateTimeField(null=True)
    comment = models.CharField(max_length=300, blank=True)

    class Meta(TenantModel.Meta):
        db_table = "approval_request"


class AIActionLog(TenantModel):
    run = models.ForeignKey(StrategistRun, on_delete=models.CASCADE, related_name="actions")
    tool_name = models.CharField(max_length=60)
    input = models.JSONField(default=dict)
    output = models.JSONField(default=dict)
    cost = models.DecimalField(max_digits=10, decimal_places=4, default=0)
    status = models.CharField(max_length=10, default="ok")
    undo_ref = models.JSONField(null=True)
    undone_at = models.DateTimeField(null=True)

    class Meta(TenantModel.Meta):
        db_table = "ai_action_log"


class KnowledgeDocument(TenantModel):
    title = models.CharField(max_length=160)
    body = models.TextField()

    class Meta(TenantModel.Meta):
        db_table = "knowledge_document"


class KnowledgeChunk(TenantModel):
    document = models.ForeignKey(KnowledgeDocument, on_delete=models.CASCADE, related_name="chunks")
    position = models.PositiveIntegerField()
    text = models.TextField()
    embedding = models.JSONField(null=True)

    class Meta(TenantModel.Meta):
        db_table = "knowledge_chunk"
