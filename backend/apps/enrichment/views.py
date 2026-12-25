"""Enrichment endpoints (FR-ENR-01..10) and the column grid (S1)."""
from django.db import transaction
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.response import Response

from apps.audit.services import record
from apps.leads import services as leads
from apps.leads.serializers import LeadOut
from shared.api import WorkspaceAPIView, page
from shared.errors import Forbidden
from shared.ratelimit import hit

from . import columns, providers, services
from .models import EnrichmentColumn, EnrichmentRun, ProviderCredential
from .verification import verify_email


class CredentialIn(serializers.Serializer):
    provider = serializers.ChoiceField(services.CREDENTIAL_PROVIDERS)
    secret = serializers.CharField(max_length=500, write_only=True, trim_whitespace=True)
    label = serializers.CharField(max_length=80, required=False, allow_blank=True, default="")
    config = serializers.DictField(required=False, default=dict)


class CredentialOut(serializers.ModelSerializer):
    masked = serializers.CharField(source="masked_suffix")

    class Meta:
        model = ProviderCredential
        fields = ["id", "provider", "label", "masked", "config", "status", "created_at"]


class EstimateIn(serializers.Serializer):
    lead_list_id = serializers.UUIDField(required=False)
    lead_ids = serializers.ListField(child=serializers.UUIDField(), required=False, max_length=services.MAX_LEADS)
    fields_ = serializers.ListField(child=serializers.ChoiceField(providers.FIELDS), min_length=1)
    provider_mode = serializers.ChoiceField(["fixed", "random", "hit_rate_per_cost"], default="hit_rate_per_cost")
    providers = serializers.ListField(child=serializers.ChoiceField(providers.DEFAULT_ORDER), required=False)
    max_spend = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=0, required=False)
    random_seed = serializers.IntegerField(min_value=0, max_value=2 ** 31 - 1, default=0)
    cache_ttl_days = serializers.IntegerField(min_value=1, max_value=365, default=30)

    def get_fields(self):
        # "fields" is reserved on Serializer, so the wire name is restored here.
        declared = super().get_fields()
        declared["fields"] = declared.pop("fields_")
        return declared


class RunIn(serializers.Serializer):
    estimate_id = serializers.UUIDField()
    confirm = serializers.BooleanField()
    max_spend = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=0, required=False)


class RunOut(serializers.ModelSerializer):
    budget_cap = serializers.FloatField()
    estimated_cost = serializers.FloatField()
    actual_cost = serializers.FloatField()
    fields_ = serializers.JSONField(source="fields")

    class Meta:
        model = EnrichmentRun
        fields = ["id", "status", "fields_", "provider_mode", "provider_order", "random_seed", "budget_cap",
                  "estimated_cost", "actual_cost", "processed", "total", "created_at", "started_at", "completed_at"]

    def to_representation(self, obj):
        data = super().to_representation(obj)
        data["fields"] = data.pop("fields_")
        return data


class ResultOut(serializers.BaseSerializer):
    def to_representation(self, r):
        return {"id": str(r.id), "lead_id": str(r.lead_id) if r.lead_id else None, "provider": r.provider,
                "status": r.status, "cost": float(r.cost), "error": r.error, "data": r.result,
                "created_at": r.created_at}


class ColumnOut(serializers.ModelSerializer):
    class Meta:
        model = EnrichmentColumn
        fields = ["id", "name", "kind", "config", "created_at"]


class ColumnIn(serializers.Serializer):
    name = serializers.CharField(max_length=80)
    kind = serializers.ChoiceField(columns.KINDS)
    config = serializers.DictField()


class ColumnRunIn(serializers.Serializer):
    lead_ids = serializers.ListField(child=serializers.UUIDField(), required=False, max_length=columns.MAX_RUN)
    lead_list_id = serializers.UUIDField(required=False)


class VerifyIn(serializers.Serializer):
    email = serializers.CharField(max_length=254)


def _data(cls, request, **kw):
    s = cls(data=request.data, **kw)
    s.is_valid(raise_exception=True)
    return s.validated_data


class _Base(WorkspaceAPIView):
    read_permission, write_permission = "enrichment.read", "enrichment.run"


class Credentials(WorkspaceAPIView):
    read_permission, write_permission = "enrichment.read", "providers.manage"

    def get(self, request, workspace_id):
        rows = ProviderCredential.objects.filter(workspace=request.workspace).order_by("provider")
        return Response(CredentialOut(rows, many=True).data)

    @extend_schema(request=CredentialIn, responses=CredentialOut)
    def post(self, request, workspace_id):
        d = _data(CredentialIn, request)
        hit("credential", str(request.workspace.id), 30, 3600)
        row = services.store_credential(request.workspace, request.user, **d)
        return Response(CredentialOut(row).data, status=201)


class CredentialDetail(WorkspaceAPIView):
    write_permission = "providers.manage"

    def delete(self, request, workspace_id, credential_id):
        services.delete_credential(request.workspace, request.user, credential_id)
        return Response(status=204)


class Providers(_Base):
    def get(self, request, workspace_id):
        rows = []
        for name in providers.DEFAULT_ORDER:
            adapter = services.adapter_for(request.workspace, name)
            rows.append({"provider": name, "sandbox": adapter.sandbox, "unit_cost": float(adapter.price),
                         "fields": list(adapter.supports)})
        return Response({"providers": rows, "fields": list(providers.FIELDS)})


class Estimate(_Base):
    @extend_schema(request=EstimateIn)
    def post(self, request, workspace_id):
        d = dict(_data(EstimateIn, request))
        hit("enrich-estimate", str(request.workspace.id), 120, 3600)
        return Response(services.estimate(
            request.workspace, request.user, fields=d.pop("fields"), provider_names=d.pop("providers", None), **d))


class Runs(_Base):
    def get(self, request, workspace_id):
        qs = EnrichmentRun.objects.filter(workspace=request.workspace).order_by("-created_at")
        if status := request.query_params.get("status"):
            qs = qs.filter(status=status)
        return page(self, qs, RunOut)

    @extend_schema(request=RunIn)
    def post(self, request, workspace_id):
        d = _data(RunIn, request)
        hit("enrich-run", str(request.workspace.id), 60, 3600)
        run = services.start_run(request.workspace, request.user, **d)
        return Response({"run_id": str(run.id), "status": run.status, "budget_cap": float(run.budget_cap)},
                        status=202)


class RunDetail(_Base):
    def get(self, request, workspace_id, run_id):
        run = services.get_run(request.workspace, run_id)
        return Response({**RunOut(run).data, **services.run_summary(request.workspace, run)})


class RunResults(_Base):
    def get(self, request, workspace_id, run_id):
        run = services.get_run(request.workspace, run_id)
        return page(self, services.results(request.workspace, run), ResultOut)


class RunCancel(_Base):
    def post(self, request, workspace_id, run_id):
        run = services.cancel_run(request.workspace, request.user, run_id)
        return Response(RunOut(run).data)


class Stats(_Base):
    def get(self, request, workspace_id):
        return Response(services.stats(request.workspace))


class Verify(_Base):
    @extend_schema(request=VerifyIn)
    def post(self, request, workspace_id):
        email = _data(VerifyIn, request)["email"]
        hit("verify", str(request.workspace.id), 300, 3600)
        status, detail = verify_email(email)
        contact = None
        from apps.contacts import services as contacts
        contact = contacts.get_by_email(request.workspace, email)
        if contact:
            contacts.set_email_status(request.workspace, contact, status, detail=detail)
        return Response({"email": email.strip().lower(), "status": status, "detail": detail})


def _column_permission(request, kind):
    # HTTP columns send lead data to an outside server: admins only.
    if kind == "http" and not request.membership.can("providers.manage"):
        raise Forbidden("Only an admin can create or run HTTP columns.")


class Columns(_Base):
    def get(self, request, workspace_id):
        rows = EnrichmentColumn.objects.filter(workspace=request.workspace).order_by("created_at")
        return Response({"columns": ColumnOut(rows, many=True).data,
                         "fields": columns.available_names(request.workspace)})

    @extend_schema(request=ColumnIn, responses=ColumnOut)
    def post(self, request, workspace_id):
        d = _data(ColumnIn, request)
        _column_permission(request, d["kind"])
        with transaction.atomic():
            column = columns.create(request.workspace, request.user, **d)
        return Response(ColumnOut(column).data, status=201)


class ColumnDetail(_Base):
    def delete(self, request, workspace_id, column_id):
        column = columns.require(request.workspace, column_id)
        record(request.workspace, request.user, "enrichment_column.deleted", column, request=request)
        column.delete()
        return Response(status=204)


class ColumnRun(_Base):
    @extend_schema(request=ColumnRunIn)
    def post(self, request, workspace_id, column_id):
        column = columns.require(request.workspace, column_id)
        _column_permission(request, column.kind)
        hit("column-run", str(request.workspace.id), 60, 3600)
        d = _data(ColumnRunIn, request)
        out = columns.run(request.workspace, column, **d)
        return Response(out, status=202 if out["status"] == "queued" else 200)


class Grid(_Base):
    """Leads with their computed column values; accepts the lead filters and `lead_list_id`."""

    def get(self, request, workspace_id):
        ws = request.workspace
        params = request.query_params.dict()
        if list_id := params.get("lead_list_id"):
            from apps.lists import services as lists
            qs = lists.queryset(ws, lists.require(ws, list_id)).order_by("-score", "id")
        else:
            qs = leads.search(ws, params)
        defined = list(EnrichmentColumn.objects.filter(workspace=ws).order_by("created_at"))

        class Row(serializers.BaseSerializer):
            def to_representation(self, lead):
                return {**LeadOut(lead).data,
                        "columns": {str(c.id): columns.value_for(lead, c.id) for c in defined}}
        response = page(self, qs, Row)
        return response
