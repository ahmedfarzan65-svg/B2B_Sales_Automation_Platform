"""Lead and import endpoints (FR-DAT-01..04, FR-DAT-07..09)."""
from django.db import transaction
from django.http import HttpResponse
from drf_spectacular.utils import extend_schema
from rest_framework.response import Response

from apps.audit.services import record
from apps.companies import services as companies
from apps.contacts import services as contacts
from shared.api import WorkspaceAPIView, page
from shared.errors import Forbidden, Invalid
from shared.ratelimit import hit

from . import importing, services
from .serializers import BulkIn, CommitIn, LeadIn, LeadOut, LeadPatch, MergeIn, PreviewIn


def _data(cls, request, **kw):
    s = cls(data=request.data, **kw)
    s.is_valid(raise_exception=True)
    return s.validated_data


class _Base(WorkspaceAPIView):
    read_permission, write_permission = "leads.read", "leads.write"


class Leads(_Base):
    def get(self, request, workspace_id):
        return page(self, services.search(request.workspace, request.query_params.dict()), LeadOut)

    @extend_schema(request=LeadIn, responses=LeadOut)
    def post(self, request, workspace_id):
        d = _data(LeadIn, request)
        ws = request.workspace
        with transaction.atomic():
            company = companies.require(ws, d["company_id"]) if d.get("company_id") else None
            contact = contacts.require(ws, d["contact_id"]) if d.get("contact_id") else None
            if company is None and d.get("company"):
                company, _ = companies.upsert(ws, d["company"])
            if contact is None and d.get("contact"):
                contact, _ = contacts.upsert(ws, d["contact"], company=company)
            version = None
            if d.get("icp_version_id"):
                from apps.icp.services import require_version
                version = require_version(ws, d["icp_version_id"])
            lead, created = services.create(ws, contact=contact, company=company, icp_version=version,
                                            actor=request.user)
        return Response(LeadOut(services.require(ws, lead.id)).data, status=201 if created else 200)


class LeadDetail(_Base):
    action_permissions = {"DELETE": "leads.delete"}

    def get(self, request, workspace_id, lead_id):
        return Response(LeadOut(services.require(request.workspace, lead_id)).data)

    @extend_schema(request=LeadPatch, responses=LeadOut)
    def patch(self, request, workspace_id, lead_id):
        d = _data(LeadPatch, request)
        ws = request.workspace
        with transaction.atomic():
            lead = services.require(ws, lead_id)
            if "status" in d:
                services.set_status(ws, lead, d["status"], actor=request.user)
            if "tags" in d or "owner_id" in d:
                if "tags" in d:
                    lead.tags = sorted(set(d["tags"]))
                if "owner_id" in d:
                    if d["owner_id"]:
                        from apps.tenancy.services import require_member
                        require_member(ws, d["owner_id"])
                    lead.owner_id = d["owner_id"]
                lead.save(update_fields=["tags", "owner", "updated_at"])
                record(ws, request.user, "lead.updated", lead, {"fields": sorted(d)}, request)
                services.invalidate(ws)
        return Response(LeadOut(services.require(ws, lead_id)).data)

    def delete(self, request, workspace_id, lead_id):
        lead = services.require(request.workspace, lead_id)
        services.delete_many(request.workspace, [lead.id], request.user)
        return Response(status=204)


class LeadStatusCounts(_Base):
    def get(self, request, workspace_id):
        return Response(services.status_counts(request.workspace))


class LeadBulk(_Base):
    @extend_schema(request=BulkIn)
    def post(self, request, workspace_id):
        d = dict(_data(BulkIn, request))
        if d["action"] == "delete" and not request.membership.can("leads.delete"):
            raise Forbidden("Only an admin can delete leads.")
        ids, action = d.pop("ids"), d.pop("action")
        return Response(services.bulk(request.workspace, request.user, ids, action, **d))


class LeadMerge(_Base):
    write_permission = "leads.delete"

    @extend_schema(request=MergeIn, responses=LeadOut)
    def post(self, request, workspace_id):
        d = _data(MergeIn, request)
        lead = services.merge(request.workspace, d["primary_id"], d["duplicate_ids"], actor=request.user)
        return Response(LeadOut(lead).data)


class LeadExport(WorkspaceAPIView):
    read_permission = "analytics.export"

    def get(self, request, workspace_id):
        qs = services.search(request.workspace, request.query_params.dict())
        response = HttpResponse(services.export_csv(request.workspace, qs), content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = 'attachment; filename="leads.csv"'
        record(request.workspace, request.user, "lead.exported", request=request)
        return response


class ImportPreviewView(WorkspaceAPIView):
    write_permission = "leads.import"

    @extend_schema(request=PreviewIn)
    def post(self, request, workspace_id):
        upload = request.FILES.get("file")
        if upload is None:
            raise Invalid("Attach a CSV or XLSX file.", fields={"file": ["Required."]})
        hit("import", str(request.workspace.id), 60, 3600)
        return Response(importing.preview(request.workspace, request.user, upload, request.data.get("mapping")))


class ImportCommitView(WorkspaceAPIView):
    write_permission = "leads.import"

    @extend_schema(request=CommitIn)
    def post(self, request, workspace_id):
        d = dict(_data(CommitIn, request))
        preview_id = d.pop("preview_id")
        return Response(importing.commit(request.workspace, request.user, preview_id, **d))
