"""CRM API (FR-CRM-01..10)."""
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework.response import Response

from apps.audit.services import record
from shared.api import WorkspaceAPIView, page
from shared.errors import Forbidden, Invalid

from . import automations, scoring, services
from . import serializers as s
from .models import Pipeline, Task

RW = {"GET": "crm.read", "POST": "crm.write", "PATCH": "crm.write", "PUT": "crm.write", "DELETE": "crm.write"}


class Base(WorkspaceAPIView):
    action_permissions = RW

    def data(self, cls, source=None, **kw):
        ser = cls(data=self.request.data if source is None else source, **kw)
        ser.is_valid(raise_exception=True)
        return ser.validated_data


def _deals(qs):
    return qs.select_related("company", "stage", "owner").prefetch_related("deal_contacts__contact")


def _deal_payload(ws, deal_id):
    return s.DealSerializer(_deals(services.filter_deals(ws)).get(id=deal_id)).data


class Pipelines(Base):
    def get(self, request, workspace_id):
        services.ensure_default_pipeline(request.workspace)
        qs = (Pipeline.objects.filter(workspace_id=request.workspace.id).prefetch_related("stages")
              .order_by("-is_default", "name"))
        return page(self, qs, s.PipelineSerializer)

    @extend_schema(request=s.PipelineIn)
    def post(self, request, workspace_id):
        d = self.data(s.PipelineIn)
        p = services.create_pipeline(request.workspace, d["name"], d.get("stages"), request.user)
        return Response(s.PipelineSerializer(p).data, status=201)


class PipelineDetail(Base):
    def get(self, request, workspace_id, pipeline_id):
        return Response(s.PipelineSerializer(services.get_pipeline(request.workspace, pipeline_id)).data)

    @extend_schema(request=s.PipelineIn)
    def patch(self, request, workspace_id, pipeline_id):
        p = services.get_pipeline(request.workspace, pipeline_id)
        p.name = self.data(s.PipelineIn, partial=True).get("name", p.name)
        p.save(update_fields=["name"])
        record(request.workspace, request.user, "pipeline.updated", p, {"name": p.name}, request)
        return Response(s.PipelineSerializer(p).data)

    def delete(self, request, workspace_id, pipeline_id):
        services.delete_pipeline(request.workspace, pipeline_id, request.user)
        return Response(status=204)


class Stages(Base):
    @extend_schema(request=s.StageIn)
    def post(self, request, workspace_id, pipeline_id):
        stage = services.add_stage(request.workspace, pipeline_id, actor=request.user, **self.data(s.StageIn))
        return Response(s.StageSerializer(stage).data, status=201)


class StageOrder(Base):
    @extend_schema(request=s.ReorderIn)
    def post(self, request, workspace_id, pipeline_id):
        services.reorder_stages(request.workspace, pipeline_id, self.data(s.ReorderIn)["stage_ids"], request.user)
        return Response(s.PipelineSerializer(services.get_pipeline(request.workspace, pipeline_id)).data)


class StageDetail(Base):
    @extend_schema(request=s.StagePatch)
    def patch(self, request, workspace_id, stage_id):
        stage = services.get_stage(request.workspace, stage_id)
        changes = self.data(s.StagePatch)
        for key, value in changes.items():
            setattr(stage, key, value)
        stage.save()
        record(request.workspace, request.user, "stage.updated", stage, {"fields": sorted(changes)}, request)
        return Response(s.StageSerializer(stage).data)

    def delete(self, request, workspace_id, stage_id):
        services.delete_stage(request.workspace, stage_id, request.user)
        return Response(status=204)


class Deals(Base):
    @extend_schema(parameters=[s.DealFilters])
    def get(self, request, workspace_id):
        f = self.data(s.DealFilters, request.query_params.dict())
        qs = _deals(services.filter_deals(request.workspace, f)).order_by(f["ordering"], "id")
        return page(self, qs, s.DealSerializer)

    @extend_schema(request=s.DealIn)
    def post(self, request, workspace_id):
        d = self.data(s.DealIn)
        deal = services.create_deal(request.workspace, actor=request.user, **d)
        return Response(_deal_payload(request.workspace, deal.id), status=201)


class DealDetail(Base):
    def get(self, request, workspace_id, deal_id):
        services.get_deal(request.workspace, deal_id)
        return Response(_deal_payload(request.workspace, deal_id))

    @extend_schema(request=s.DealPatch)
    def patch(self, request, workspace_id, deal_id):
        services.update_deal(request.workspace, deal_id, self.data(s.DealPatch), request.user)
        return Response(_deal_payload(request.workspace, deal_id))

    def delete(self, request, workspace_id, deal_id):
        services.delete_deal(request.workspace, deal_id, request.user)
        return Response(status=204)


class DealMerge(Base):
    @extend_schema(request=s.DealMergeIn)
    def post(self, request, workspace_id, deal_id):
        services.merge_deals(request.workspace, deal_id, self.data(s.DealMergeIn)["duplicate_ids"], request.user)
        return Response(_deal_payload(request.workspace, deal_id))


class DealStage(Base):
    @extend_schema(request=s.DealStageIn)
    def patch(self, request, workspace_id, deal_id):
        d = self.data(s.DealStageIn)
        services.move_deal(request.workspace, deal_id, d["stage_id"], actor=request.user, reason=d["reason"],
                           source=d["source"], expected_stage_id=d.get("expected_stage_id"))
        return Response(_deal_payload(request.workspace, deal_id))


class Forecast(Base):
    @extend_schema(parameters=[s.DealFilters])
    def get(self, request, workspace_id):
        f = self.data(s.DealFilters, request.query_params.dict())
        return Response(services.forecast(request.workspace, f.pop("pipeline_id", None), f))


class Tasks(Base):
    def get(self, request, workspace_id):
        p = request.query_params
        qs = Task.objects.select_related("assignee").filter(workspace_id=request.workspace.id)
        assignee = p.get("assignee")
        if assignee == "me":
            qs = qs.filter(assignee=request.user)
        elif assignee:
            qs = qs.filter(assignee_id=self.data(s.EntityRef, {"entity_type": "deal", "entity_id": assignee})
                           ["entity_id"])
        for field in ("status", "kind"):
            if p.get(field):
                qs = qs.filter(**{field: p[field]})
        for field in ("contact_id", "deal_id"):
            if p.get(field):
                qs = qs.filter(**{field: self.data(s.EntityRef, {"entity_type": "deal",
                                                                 "entity_id": p[field]})["entity_id"]})
        due = p.get("due")
        now = timezone.now()
        if due == "overdue":
            qs = qs.filter(status="open", due_at__lt=now)
        elif due == "today":
            qs = qs.filter(due_at__date=now.date())
        elif due == "week":
            qs = qs.filter(due_at__gte=now, due_at__lt=now + timezone.timedelta(days=7))
        if p.get("q"):
            qs = qs.filter(Q(title__icontains=p["q"]) | Q(notes__icontains=p["q"]))
        ordering = p.get("ordering", "due_at")
        if ordering not in ("due_at", "-due_at", "created_at", "-created_at", "title"):
            raise Invalid("Unknown ordering.")
        return page(self, qs.order_by(ordering, "id"), s.TaskSerializer)

    @extend_schema(request=s.TaskIn)
    def post(self, request, workspace_id):
        d = self.data(s.TaskIn)
        d.setdefault("assignee_id", request.user.id)
        task = services.create_task(request.workspace, actor=request.user, **d)
        record(request.workspace, request.user, "task.created", task, {"kind": task.kind}, request)
        return Response(s.TaskSerializer(task).data, status=201)


class TaskDetail(Base):
    def get(self, request, workspace_id, task_id):
        return Response(s.TaskSerializer(services.get_task(request.workspace, task_id)).data)

    @extend_schema(request=s.TaskPatch)
    def patch(self, request, workspace_id, task_id):
        changes = self.data(s.TaskPatch)
        task = services.update_task(request.workspace, task_id, changes, request.user)
        record(request.workspace, request.user, "task.updated", task, {"fields": sorted(changes)}, request)
        return Response(s.TaskSerializer(task).data)

    def delete(self, request, workspace_id, task_id):
        with transaction.atomic():
            task = services.get_task(request.workspace, task_id)
            record(request.workspace, request.user, "task.deleted", task, request=request)
            task.delete()
        return Response(status=204)


class TaskComplete(Base):
    @extend_schema(request=s.CompleteIn)
    def post(self, request, workspace_id, task_id):
        task = services.complete_task(request.workspace, task_id, self.data(s.CompleteIn)["note"], request.user)
        record(request.workspace, request.user, "task.completed", task, request=request)
        return Response(s.TaskSerializer(task).data)


class Timeline(Base):
    def get(self, request, workspace_id, entity_type, entity_id):
        services.check_entity(request.workspace, entity_type, entity_id)
        return page(self, services.timeline(request.workspace, entity_type, entity_id), s.ActivitySerializer)


class Notes(Base):
    @extend_schema(parameters=[s.EntityRef])
    def get(self, request, workspace_id):
        d = self.data(s.EntityRef, request.query_params.dict())
        return page(self, services.notes(request.workspace, **d), s.NoteSerializer)

    @extend_schema(request=s.NoteIn)
    def post(self, request, workspace_id):
        d = self.data(s.NoteIn)
        note = services.add_note(request.workspace, d["entity_type"], d["entity_id"], d["body"], request.user)
        record(request.workspace, request.user, "note.created", note, {"entity_type": d["entity_type"]}, request)
        return Response({**s.NoteSerializer(note).data, "mentioned": note.mentioned}, status=201)


class NoteDetail(Base):
    def _own(self, note_id):
        note = services.get_note(self.request.workspace, note_id)
        if note.author_id != self.request.user.id and not self.request.membership.can("workspace.configure"):
            raise Forbidden("Only the author or an admin can change this note.")
        return note

    @extend_schema(request=s.NoteBody)
    def patch(self, request, workspace_id, note_id):
        with transaction.atomic():
            note = services.update_note(request.workspace, self._own(note_id), self.data(s.NoteBody)["body"],
                                        request.user)
            record(request.workspace, request.user, "note.updated", note, request=request)
        return Response({**s.NoteSerializer(note).data, "mentioned": note.mentioned})

    def delete(self, request, workspace_id, note_id):
        with transaction.atomic():
            note = self._own(note_id)
            record(request.workspace, request.user, "note.deleted", note, request=request)
            note.delete()
        return Response(status=204)


class LeadScoring(Base):
    """FR-CRM-08: live score versus baselines on this workspace's own outcomes."""

    def get(self, request, workspace_id):
        try:
            k = max(1, min(int(request.query_params.get("k", 0)), 1000)) if request.query_params.get("k") else None
        except ValueError:
            raise Invalid("k must be a whole number.")
        return Response(scoring.evaluate(scoring.lead_rows(request.workspace), k))


class RuleBase(Base):
    """Members may read rules; changing what happens automatically is workspace configuration."""
    action_permissions = {"GET": "crm.read", "POST": "workspace.configure", "PATCH": "workspace.configure",
                          "DELETE": "workspace.configure"}


class AutomationRules(RuleBase):
    def get(self, request, workspace_id):
        return page(self, automations.queryset(request.workspace), s.RuleSerializer)

    @extend_schema(request=s.RuleIn)
    def post(self, request, workspace_id):
        rule = automations.save(request.workspace, request.user, self.data(s.RuleIn))
        return Response(s.RuleSerializer(rule).data, status=201)


class AutomationRuleDetail(RuleBase):
    @extend_schema(request=s.RuleIn)
    def patch(self, request, workspace_id, rule_id):
        rule = automations.require(request.workspace, rule_id)
        rule = automations.save(request.workspace, request.user, self.data(s.RuleIn, partial=True), rule)
        return Response(s.RuleSerializer(rule).data)

    def delete(self, request, workspace_id, rule_id):
        automations.delete(request.workspace, automations.require(request.workspace, rule_id), request.user)
        return Response(status=204)
