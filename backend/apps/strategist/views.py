"""Strategist API (blueprint 7.2: runs, approvals, actions/undo)."""
from django.db import transaction
from drf_spectacular.utils import extend_schema
from rest_framework.response import Response

from apps.audit.services import record
from shared.api import WorkspaceAPIView, page
from shared.errors import NotFound, RuleFailed
from shared.ratelimit import hit

from . import rag, services, tools
from . import serializers as s
from .models import AIActionLog, ApprovalRequest, KnowledgeDocument, StrategistRun


class Base(WorkspaceAPIView):
    action_permissions = {"GET": "strategist.read"}

    def data(self, cls, **kw):
        ser = cls(data=self.request.data, **kw)
        ser.is_valid(raise_exception=True)
        return ser.validated_data

    def filtered(self, qs, *fields):
        for field in fields:
            value = self.request.query_params.get(field)
            if value:
                qs = qs.filter(**{field: value})
        return qs.filter(workspace_id=self.request.workspace.id)


class Runs(Base):
    action_permissions = {"GET": "strategist.read", "POST": "strategist.run"}

    def get(self, request, workspace_id):
        qs = self.filtered(StrategistRun.objects.select_related("actor"), "status", "trigger")
        return page(self, qs.order_by("-created_at"), s.RunSerializer)

    @extend_schema(request=s.RunIn)
    def post(self, request, workspace_id):
        hit("strategist-run", str(request.workspace.id), 30, 3600)
        run = services.create_run(request.workspace, actor=request.user, **self.data(s.RunIn))
        return Response({**s.RunSerializer(run).data, "run_id": str(run.id)}, status=202)


class RunDetail(Base):
    def get(self, request, workspace_id, run_id):
        run = services.get_run(request.workspace, run_id)
        return Response({
            **s.RunSerializer(run).data,
            "actions": s.ActionSerializer(run.actions.order_by("created_at"), many=True).data,
            "approvals": s.ApprovalSerializer(run.approvals.select_related("run", "reviewed_by"), many=True).data})


class RunRating(Base):
    action_permissions = {"POST": "strategist.run"}

    @extend_schema(request=s.RatingIn)
    def post(self, request, workspace_id, run_id):
        d = self.data(s.RatingIn)
        services.rate_run(request.workspace, run_id, request.user, d["rating"], d["comment"])
        return Response({"run_id": str(run_id), "rating": d["rating"]}, status=201)


class Approvals(Base):
    def get(self, request, workspace_id):
        qs = self.filtered(ApprovalRequest.objects.select_related("run", "reviewed_by"), "status")
        return page(self, qs.order_by("-created_at"), s.ApprovalSerializer)


class Decision(Base):
    action_permissions = {"POST": "strategist.approve"}

    @extend_schema(request=s.ApproveIn)
    def post(self, request, workspace_id, approval_id, decision):
        if getattr(request, "api_key", None) is not None:
            raise RuleFailed("Approvals must be made by a signed-in person.")
        if decision == "approve":
            d = self.data(s.ApproveIn)
            row = services.approve(request.workspace, approval_id, request.user, request.membership.role,
                                   edited_payload=d.get("edited_payload"), comment=d["comment"],
                                   expected_fingerprint=d.get("fingerprint"))
        elif decision == "reject":
            row = services.reject(request.workspace, approval_id, request.user, self.data(s.RejectIn)["comment"])
        else:
            raise NotFound()
        return Response(s.ApprovalSerializer(row).data)


class Actions(Base):
    def get(self, request, workspace_id):
        qs = self.filtered(AIActionLog.objects.all(), "status", "tool_name")
        return page(self, qs.order_by("-created_at"), s.ActionSerializer)


class Undo(Base):
    action_permissions = {"POST": "strategist.approve"}

    @extend_schema(request=None)
    def post(self, request, workspace_id, action_id):
        row = services.undo(request.workspace, action_id, request.user, request.membership.role)
        return Response(s.ActionSerializer(row).data)


class Tools(Base):
    def get(self, request, workspace_id):
        return Response([t.schema() for t in tools.REGISTRY.values()])


class Settings(Base):
    action_permissions = {"GET": "strategist.read", "PATCH": "strategist.configure"}

    def get(self, request, workspace_id):
        return Response(services.settings_for(request.workspace))

    @extend_schema(request=s.SettingsIn)
    def patch(self, request, workspace_id):
        return Response(services.update_settings(request.workspace, request.user, self.data(s.SettingsIn)))


class Documents(Base):
    action_permissions = {"GET": "strategist.read", "POST": "strategist.run"}

    def get(self, request, workspace_id):
        qs = self.filtered(KnowledgeDocument.objects.all())
        if request.query_params.get("q"):
            qs = qs.filter(title__icontains=request.query_params["q"])
        return page(self, qs.order_by("-created_at"), s.DocumentSerializer)

    @extend_schema(request=s.DocumentIn)
    def post(self, request, workspace_id):
        if KnowledgeDocument.objects.filter(workspace_id=request.workspace.id).count() >= rag.MAX_DOCUMENTS:
            raise RuleFailed("The knowledge base is full.")
        doc = rag.save_document(request.workspace, **self.data(s.DocumentIn))
        record(request.workspace, request.user, "knowledge.created", doc, {"title": doc.title}, request)
        return Response(s.DocumentSerializer(doc).data, status=201)


class DocumentDetail(Base):
    action_permissions = {"GET": "strategist.read", "PATCH": "strategist.run", "DELETE": "strategist.run"}

    def doc(self, document_id):
        found = KnowledgeDocument.objects.filter(workspace_id=self.request.workspace.id, id=document_id).first()
        if found is None:
            raise NotFound()
        return found

    def get(self, request, workspace_id, document_id):
        return Response(s.DocumentSerializer(self.doc(document_id)).data)

    @extend_schema(request=s.DocumentIn)
    def patch(self, request, workspace_id, document_id):
        doc = self.doc(document_id)
        d = self.data(s.DocumentIn, partial=True)
        doc = rag.save_document(request.workspace, title=d.get("title", doc.title), body=d.get("body", doc.body),
                                document=doc)
        record(request.workspace, request.user, "knowledge.updated", doc, {"fields": sorted(d)}, request)
        return Response(s.DocumentSerializer(doc).data)

    def delete(self, request, workspace_id, document_id):
        with transaction.atomic():
            doc = self.doc(document_id)
            record(request.workspace, request.user, "knowledge.deleted", doc, {"title": doc.title}, request)
            doc.delete()
        return Response(status=204)


class WorkflowSuggestions(Base):
    def get(self, request, workspace_id):
        return Response(services.workflow_suggestions(request.workspace))


class Evaluation(Base):
    def get(self, request, workspace_id):
        return Response(services.evaluation_summary(request.workspace))
