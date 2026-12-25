from django.db import models
from django.utils import timezone

from shared.models import TenantModel, UUIDModel


class Pipeline(TenantModel):
    name = models.CharField(max_length=100)
    is_default = models.BooleanField(default=False)

    class Meta(TenantModel.Meta):
        db_table = "pipeline"


class PipelineStage(TenantModel):
    pipeline = models.ForeignKey(Pipeline, on_delete=models.CASCADE, related_name="stages")
    name = models.CharField(max_length=80)
    sort_order = models.PositiveIntegerField()
    probability = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    kind = models.CharField(max_length=5, default="open")  # open|won|lost

    class Meta(TenantModel.Meta):
        db_table = "pipeline_stage"
        ordering = ["sort_order"]
        constraints = [models.UniqueConstraint(fields=["pipeline", "sort_order"], name="uq_stage_order",
                                               deferrable=models.Deferrable.DEFERRED)]


class Deal(TenantModel):
    company = models.ForeignKey("companies.Company", on_delete=models.PROTECT, related_name="+")
    stage = models.ForeignKey(PipelineStage, on_delete=models.PROTECT, related_name="deals")
    name = models.CharField(max_length=160)
    value = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    currency = models.CharField(max_length=3, default="USD")
    close_date = models.DateField(null=True, blank=True)
    owner = models.ForeignKey("accounts.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    stage_changed_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta(TenantModel.Meta):
        db_table = "deal"
        indexes = [models.Index(fields=["workspace", "stage"])]


class DealContact(TenantModel):
    deal = models.ForeignKey(Deal, on_delete=models.CASCADE, related_name="deal_contacts")
    contact = models.ForeignKey("contacts.Contact", on_delete=models.CASCADE, related_name="+")

    class Meta(TenantModel.Meta):
        db_table = "deal_contact"
        constraints = [models.UniqueConstraint(fields=["deal", "contact"], name="uq_deal_contact")]


class Task(TenantModel):
    title = models.CharField(max_length=200)
    kind = models.CharField(max_length=10, default="todo")  # todo|linkedin|call
    assignee = models.ForeignKey("accounts.User", null=True, blank=True, on_delete=models.SET_NULL,
                                 related_name="+")
    contact = models.ForeignKey("contacts.Contact", null=True, blank=True, on_delete=models.CASCADE,
                                related_name="+")
    deal = models.ForeignKey(Deal, null=True, blank=True, on_delete=models.CASCADE, related_name="+")
    due_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=10, default="open")  # open|done|cancelled
    notes = models.TextField(blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta(TenantModel.Meta):
        db_table = "task"
        indexes = [models.Index(fields=["workspace", "assignee", "due_at"])]


class Activity(TenantModel):
    entity_type = models.CharField(max_length=10)  # contact|company|deal
    entity_id = models.UUIDField()
    activity_type = models.CharField(max_length=30)
    summary = models.CharField(max_length=300)
    payload = models.JSONField(default=dict, blank=True)
    actor = models.ForeignKey("accounts.User", null=True, on_delete=models.SET_NULL, related_name="+")
    occurred_at = models.DateTimeField(default=timezone.now)

    class Meta(TenantModel.Meta):
        db_table = "activity"
        ordering = ["-occurred_at"]
        indexes = [models.Index(fields=["workspace", "entity_type", "entity_id", "-occurred_at"])]


class Note(TenantModel):
    entity_type = models.CharField(max_length=10)
    entity_id = models.UUIDField()
    body = models.TextField()
    author = models.ForeignKey("accounts.User", null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta(TenantModel.Meta):
        db_table = "note"


class AutomationRule(TenantModel):
    """A user-defined "when this happens, do that" rule (blueprint 18.2). See automations.py."""
    name = models.CharField(max_length=100)
    trigger = models.CharField(max_length=20)  # automations.TRIGGERS
    conditions = models.JSONField(default=dict, blank=True)
    actions = models.JSONField(default=list)
    enabled = models.BooleanField(default=True)
    created_by = models.ForeignKey("accounts.User", null=True, on_delete=models.SET_NULL, related_name="+")
    run_count = models.PositiveIntegerField(default=0)
    last_run_at = models.DateTimeField(null=True, blank=True)
    last_error = models.CharField(max_length=300, blank=True)

    class Meta(TenantModel.Meta):
        db_table = "automation_rule"
