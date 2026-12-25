"""Contact endpoints (FR-DAT-01, FR-DAT-04, FR-DAT-05)."""
from django.db import transaction
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.response import Response

from apps.audit.services import record
from apps.companies.services import provenance
from shared.api import WorkspaceAPIView, page

from . import services
from .models import Contact


class ContactOut(serializers.ModelSerializer):
    company = serializers.SerializerMethodField()
    quality_score = serializers.SerializerMethodField()

    class Meta:
        model = Contact
        fields = ["id", "company", "first_name", "last_name", "job_title", "seniority", "email", "email_status",
                  "phone", "linkedin_url", "lawful_basis", "consent_source", "attributes", "quality_score",
                  "created_at", "updated_at"]

    def get_company(self, obj):
        c = obj.company
        return {"id": str(c.id), "name": c.name, "domain": c.normalized_domain} if c else None

    def get_quality_score(self, obj):
        return obj.attributes.get("quality_score", 0)


class ContactIn(serializers.Serializer):
    company_id = serializers.UUIDField(required=False, allow_null=True)
    company_name = serializers.CharField(max_length=200, required=False, allow_blank=True)
    company_domain = serializers.CharField(max_length=253, required=False, allow_blank=True)
    first_name = serializers.CharField(max_length=80, required=False, allow_blank=True)
    last_name = serializers.CharField(max_length=80, required=False, allow_blank=True)
    job_title = serializers.CharField(max_length=120, required=False, allow_blank=True)
    seniority = serializers.CharField(max_length=40, required=False, allow_blank=True)
    email = serializers.EmailField(required=False, allow_blank=True, allow_null=True)
    phone = serializers.CharField(max_length=32, required=False, allow_blank=True)
    linkedin_url = serializers.CharField(max_length=300, required=False, allow_blank=True)
    lawful_basis = serializers.ChoiceField(
        ["", "legitimate_interest", "consent", "contract", "legal_obligation"], required=False)
    consent_source = serializers.CharField(max_length=200, required=False, allow_blank=True)
    custom = serializers.DictField(required=False)


class MergeIn(serializers.Serializer):
    primary_id = serializers.UUIDField()
    duplicate_ids = serializers.ListField(child=serializers.UUIDField(), min_length=1, max_length=50)


def _data(cls, request, **kw):
    s = cls(data=request.data, **kw)
    s.is_valid(raise_exception=True)
    return s.validated_data


class _Base(WorkspaceAPIView):
    read_permission, write_permission = "leads.read", "leads.write"


class Contacts(_Base):
    def get(self, request, workspace_id):
        return page(self, services.search(request.workspace, request.query_params.dict()), ContactOut)

    @extend_schema(request=ContactIn, responses=ContactOut)
    def post(self, request, workspace_id):
        data = _data(ContactIn, request)
        with transaction.atomic():
            contact, created = services.upsert(request.workspace, data)
            record(request.workspace, request.user, "contact.created" if created else "contact.updated",
                   contact, request=request)
        return Response(ContactOut(contact).data, status=201 if created else 200)


class ContactDetail(_Base):
    action_permissions = {"DELETE": "leads.delete"}

    def get(self, request, workspace_id, contact_id):
        contact = services.require(request.workspace, contact_id)
        return Response({**ContactOut(contact).data,
                         "provenance": provenance(request.workspace, "contact", contact.id)})

    @extend_schema(request=ContactIn, responses=ContactOut)
    def patch(self, request, workspace_id, contact_id):
        contact = services.require(request.workspace, contact_id)
        data = _data(ContactIn, request, partial=True)
        ws = request.workspace
        with transaction.atomic():
            company = None
            if data.get("company_id"):
                from apps.companies.services import require as require_company
                company = require_company(ws, data["company_id"])
            services.apply_update(ws, contact, data, company=company, mode="overwrite")
            cleared = [k for k, v in data.items() if k in services.FIELDS and v in ("", None)]
            for key in cleared:
                setattr(contact, key, None if key == "email" else "")
            if "company_id" in data and data["company_id"] is None:
                contact.company = None
                cleared.append("company_id")
            if cleared:
                if "email" in cleared:
                    contact.email_status = "unknown"
                contact.save()
            record(ws, request.user, "contact.updated", contact, {"fields": sorted(data)}, request)
        return Response(ContactOut(contact).data)

    def delete(self, request, workspace_id, contact_id):
        contact = services.require(request.workspace, contact_id)
        from apps.companies.services import delete_provenance
        from apps.leads.services import invalidate
        with transaction.atomic():
            record(request.workspace, request.user, "contact.deleted", contact, request=request)
            delete_provenance(request.workspace, "contact", [contact.id])
            contact.delete()
            invalidate(request.workspace)
        return Response(status=204)


class ContactProvenance(_Base):
    def get(self, request, workspace_id, contact_id):
        contact = services.require(request.workspace, contact_id)
        return Response(provenance(request.workspace, "contact", contact.id))


class ContactDuplicates(_Base):
    def get(self, request, workspace_id):
        return Response(services.duplicate_suggestions(request.workspace))


class ContactMerge(_Base):
    write_permission = "leads.delete"

    @extend_schema(request=MergeIn, responses=ContactOut)
    def post(self, request, workspace_id):
        d = _data(MergeIn, request)
        contact = services.merge(request.workspace, d["primary_id"], d["duplicate_ids"], actor=request.user)
        return Response(ContactOut(contact).data)
