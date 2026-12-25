"""Company endpoints (FR-DAT-01, FR-DAT-04, FR-ICP-06)."""
from django.db import transaction
from django.http import HttpResponse
from drf_spectacular.utils import extend_schema
from rest_framework.response import Response

from apps.audit.services import record
from shared.api import WorkspaceAPIView, page
from shared.errors import Invalid

from . import services
from .serializers import CompanyIn, CompanyOut, CustomFieldSerializer, MergeIn


def _data(cls, request, **kw):
    s = cls(data=request.data, **kw)
    s.is_valid(raise_exception=True)
    return s.validated_data


class _Read(WorkspaceAPIView):
    read_permission, write_permission = "leads.read", "leads.write"


class Companies(_Read):
    def get(self, request, workspace_id):
        qs = services.with_counts(services.search(request.workspace, request.query_params.dict()))
        return page(self, qs, CompanyOut)

    @extend_schema(request=CompanyIn, responses=CompanyOut)
    def post(self, request, workspace_id):
        data = _data(CompanyIn, request)
        with transaction.atomic():
            company, created = services.upsert(request.workspace, data)
            record(request.workspace, request.user, "company.created" if created else "company.updated",
                   company, request=request)
        return Response(CompanyOut(company).data, status=201 if created else 200)


class CompanyDetail(_Read):
    action_permissions = {"DELETE": "leads.delete"}

    def get(self, request, workspace_id, company_id):
        company = services.require(request.workspace, company_id)
        return Response({**CompanyOut(company).data,
                         "contact_count": company.contacts.count(),
                         "provenance": services.provenance(request.workspace, "company", company.id)})

    @extend_schema(request=CompanyIn, responses=CompanyOut)
    def patch(self, request, workspace_id, company_id):
        company = services.require(request.workspace, company_id)
        data = _data(CompanyIn, request, partial=True)
        with transaction.atomic():
            services.apply_update(request.workspace, company, data, mode="overwrite")
            # A manual edit may also clear a value.
            cleared = [k for k, v in data.items() if k in services.FIELDS and k != "name" and v in ("", None)]
            for key in cleared:
                setattr(company, key, None if key == "employee_count" else "")
            if cleared:
                company.save()
            record(request.workspace, request.user, "company.updated", company,
                   {"fields": sorted(data)}, request)
        return Response(CompanyOut(company).data)

    def delete(self, request, workspace_id, company_id):
        company = services.require(request.workspace, company_id)
        with transaction.atomic():
            record(request.workspace, request.user, "company.deleted", company, request=request)
            services.delete(request.workspace, company)
        return Response(status=204)


class CompanyProvenance(_Read):
    def get(self, request, workspace_id, company_id):
        company = services.require(request.workspace, company_id)
        return Response(services.provenance(request.workspace, "company", company.id))


class CompanyFacets(_Read):
    def get(self, request, workspace_id):
        return Response(services.facets(request.workspace))


class CompanyDuplicates(_Read):
    def get(self, request, workspace_id):
        return Response(services.duplicate_suggestions(request.workspace))


class CompanyMerge(_Read):
    write_permission = "leads.delete"

    @extend_schema(request=MergeIn, responses=CompanyOut)
    def post(self, request, workspace_id):
        d = _data(MergeIn, request)
        company = services.merge(request.workspace, d["primary_id"], d["duplicate_ids"], actor=request.user)
        return Response(CompanyOut(company).data)


class CompanyExport(WorkspaceAPIView):
    read_permission = "analytics.export"

    def get(self, request, workspace_id):
        response = HttpResponse(services.export_csv(request.workspace, request.query_params.dict()),
                                content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = 'attachment; filename="companies.csv"'
        record(request.workspace, request.user, "company.exported", request=request)
        return response


class CompanyImport(WorkspaceAPIView):
    """POST /companies/import: multipart `file` (CSV/XLSX) plus optional `mapping` JSON."""
    write_permission = "leads.import"

    def post(self, request, workspace_id):
        from apps.leads.services import import_companies
        upload = request.FILES.get("file")
        if upload is None:
            raise Invalid("Attach a CSV or XLSX file.", fields={"file": ["Required."]})
        return Response(import_companies(request.workspace, request.user, upload,
                                         request.data.get("mapping")), status=200)


class CustomFields(WorkspaceAPIView):
    read_permission, write_permission = "leads.read", "workspace.configure"

    def get(self, request, workspace_id):
        entity = request.query_params.get("entity_type")
        rows = [d for e in ([entity] if entity else ["company", "contact"])
                for d in services.custom_definitions(request.workspace, e)]
        return Response(CustomFieldSerializer(rows, many=True).data)

    @extend_schema(request=CustomFieldSerializer, responses=CustomFieldSerializer)
    def post(self, request, workspace_id):
        d = _data(CustomFieldSerializer, request)
        field = services.define_custom_field(request.workspace, **d)
        record(request.workspace, request.user, "custom_field.created", field, request=request)
        return Response(CustomFieldSerializer(field).data, status=201)


class CustomFieldDetail(WorkspaceAPIView):
    write_permission = "workspace.configure"

    def delete(self, request, workspace_id, field_id):
        services.delete_custom_field(request.workspace, field_id)
        record(request.workspace, request.user, "custom_field.deleted", request=request,
               metadata={"id": str(field_id)})
        return Response(status=204)
