"""ICP endpoints (FR-ICP-01..08)."""
from django.db import transaction
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.response import Response

from apps.audit.services import record
from apps.companies.serializers import CompanyOut
from shared.api import WorkspaceAPIView, page
from shared.errors import Invalid
from shared.ratelimit import hit

from . import services
from .models import ICP, ICPSource, ICPVersion


class ICPOut(serializers.ModelSerializer):
    class Meta:
        model = ICP
        fields = ["id", "name", "status", "source_type", "website_url", "description", "current_version",
                  "personas", "created_at"]


class VersionOut(serializers.ModelSerializer):
    icp_id = serializers.UUIDField()

    class Meta:
        model = ICPVersion
        fields = ["id", "icp_id", "version_no", "attributes", "rationale", "weights", "model_name", "created_at"]


class ScoreOut(serializers.BaseSerializer):
    def to_representation(self, obj):
        return {"company": CompanyOut(obj.company).data, "score": float(obj.score), "method": obj.method,
                "contributions": obj.contributions}


class ICPIn(serializers.Serializer):
    name = serializers.CharField(max_length=140)
    status = serializers.ChoiceField(["draft", "active", "archived"], required=False)
    website_url = serializers.URLField(max_length=200, required=False, allow_blank=True)
    description = serializers.CharField(max_length=10_000, required=False, allow_blank=True)
    attributes = serializers.DictField(required=False)
    rationale = serializers.DictField(required=False)
    weights = serializers.DictField(required=False)


class VersionIn(serializers.Serializer):
    attributes = serializers.DictField()
    rationale = serializers.DictField(required=False)
    weights = serializers.DictField(required=False)
    job_id = serializers.UUIDField(required=False)


class GenerateIn(serializers.Serializer):
    name = serializers.CharField(max_length=140)
    website_url = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")
    description = serializers.CharField(max_length=10_000, required=False, allow_blank=True, default="")
    seed_company_ids = serializers.ListField(child=serializers.UUIDField(), required=False, max_length=100,
                                             default=list)
    target_goal = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")


class ScoreIn(serializers.Serializer):
    method = serializers.ChoiceField(["rules", "embedding"], default="rules")
    company_ids = serializers.ListField(child=serializers.UUIDField(), required=False, max_length=5000)
    version_no = serializers.IntegerField(required=False, min_value=1)


class SeedsIn(serializers.Serializer):
    company_ids = serializers.ListField(child=serializers.UUIDField(), max_length=100)


class PersonaIn(serializers.Serializer):
    name = serializers.CharField(max_length=80)
    job_titles = serializers.ListField(child=serializers.CharField(max_length=80), required=False, max_length=30)
    seniorities = serializers.ListField(child=serializers.CharField(max_length=80), required=False, max_length=30)
    notes = serializers.CharField(max_length=500, required=False, allow_blank=True)


class PersonasIn(serializers.Serializer):
    personas = PersonaIn(many=True, max_length=services.MAX_PERSONAS)


class LookalikeIn(serializers.Serializer):
    icp_id = serializers.UUIDField(required=False)
    seed_company_ids = serializers.ListField(child=serializers.UUIDField(), required=False, max_length=100)
    method = serializers.ChoiceField(["embedding", "rules"], default="embedding")
    limit = serializers.IntegerField(min_value=1, max_value=200, default=25)
    filters = serializers.DictField(required=False)


def _data(cls, request, **kw):
    s = cls(data=request.data, **kw)
    s.is_valid(raise_exception=True)
    return s.validated_data


class _Base(WorkspaceAPIView):
    read_permission, write_permission = "icp.read", "icp.write"


def _detail(ws, icp):
    version = services.current_version(ws, icp)
    return {**ICPOut(icp).data,
            "version": VersionOut(version).data if version else None,
            "seeds": [{"id": str(c.id), "name": c.name} for c in services.seed_companies(ws, icp)],
            "sources": [{"id": str(s.id), "url": s.source_url, "type": s.source_type, "status": s.fetch_status,
                         "retrieved_at": s.retrieved_at, "excerpt": s.excerpt[:500]}
                        for s in ICPSource.objects.filter(workspace=ws, icp=icp).order_by("-retrieved_at")[:10]],
            "latest_job": next(({"id": str(j.id), "status": j.status, "error": j.error}
                                for j in icp.jobs.order_by("-created_at")[:1]), None)}


class ICPs(_Base):
    def get(self, request, workspace_id):
        qs = ICP.objects.filter(workspace=request.workspace).order_by("-created_at")
        if q := request.query_params.get("q"):
            qs = qs.filter(name__icontains=q)
        if status := request.query_params.get("status"):
            qs = qs.filter(status=status)
        return page(self, qs, ICPOut)

    @extend_schema(request=ICPIn, responses=ICPOut)
    def post(self, request, workspace_id):
        d = _data(ICPIn, request)
        with transaction.atomic():
            icp = services.create(
                request.workspace, request.user, name=d["name"], website_url=d.get("website_url", ""),
                description=d.get("description", ""), attributes=d.get("attributes"),
                rationale=d.get("rationale"), weights=d.get("weights"))
        return Response(_detail(request.workspace, icp), status=201)


class ICPGenerate(_Base):
    @extend_schema(request=GenerateIn)
    def post(self, request, workspace_id):
        d = _data(GenerateIn, request)
        hit("icp-generate", str(request.workspace.id), 30, 3600)
        job, snapshot = services.request_generation(request.workspace, request.user, **d)
        return Response({"job_id": str(job.id), "icp_id": str(job.icp_id), "status": job.status,
                         "source_snapshot_id": str(snapshot.id)}, status=202)


class ICPJobDetail(_Base):
    def get(self, request, workspace_id, job_id):
        job = services.get_job(request.workspace, job_id)
        return Response({"job_id": str(job.id), "icp_id": str(job.icp_id), "status": job.status,
                         "error": job.error, "result": job.result or None, "created_at": job.created_at})


class ICPDetail(_Base):
    def get(self, request, workspace_id, icp_id):
        return Response(_detail(request.workspace, services.require(request.workspace, icp_id)))

    @extend_schema(request=ICPIn)
    def patch(self, request, workspace_id, icp_id):
        ws = request.workspace
        icp = services.require(ws, icp_id)
        d = dict(_data(ICPIn, request, partial=True))
        version = {k: d.pop(k) for k in ("attributes", "rationale", "weights") if k in d}
        with transaction.atomic():
            if "attributes" in version:
                services.add_version(ws, icp, version["attributes"], request.user,
                                     rationale=version.get("rationale"), weights=version.get("weights"))
            elif version:
                raise Invalid("Send attributes together with rationale or weights.")
            if d:
                services.update(ws, icp, request.user, **d)
        return Response(_detail(ws, icp))

    def delete(self, request, workspace_id, icp_id):
        services.delete(request.workspace, services.require(request.workspace, icp_id), request.user)
        return Response(status=204)


class ICPVersions(_Base):
    def get(self, request, workspace_id, icp_id):
        icp = services.require(request.workspace, icp_id)
        return page(self, ICPVersion.objects.filter(workspace=request.workspace, icp=icp)
                    .order_by("-version_no"), VersionOut)

    @extend_schema(request=VersionIn, responses=VersionOut)
    def post(self, request, workspace_id, icp_id):
        ws = request.workspace
        icp = services.require(ws, icp_id)
        d = _data(VersionIn, request)
        rationale, model = d.get("rationale"), "manual"
        if d.get("job_id"):
            job = services.get_job(ws, d["job_id"])
            if job.icp_id != icp.id or job.status != "done":
                raise Invalid("That draft is not available for this ICP.", fields={"job_id": ["Invalid."]})
            rationale = rationale or job.result.get("rationale")
            model = job.result.get("model", "local")
        version = services.add_version(ws, icp, d["attributes"], request.user, rationale=rationale,
                                       weights=d.get("weights"), model_name=model)
        return Response(VersionOut(version).data, status=201)


class ICPCompare(_Base):
    def get(self, request, workspace_id, icp_id):
        icp = services.require(request.workspace, icp_id)
        try:
            a, b = int(request.query_params["a"]), int(request.query_params["b"])
        except (KeyError, ValueError):
            raise Invalid("Give two version numbers as ?a=1&b=2.")
        return Response(services.compare(request.workspace, icp, a, b))


def _version_for(ws, icp, number=None):
    number = number or icp.current_version
    version = ICPVersion.objects.filter(workspace=ws, icp=icp, version_no=number).first()
    if version is None:
        raise Invalid("Save an ICP version first.", fields={"version_no": ["No such version."]})
    return version


class ICPScore(_Base):
    @extend_schema(request=ScoreIn)
    def post(self, request, workspace_id, icp_id):
        ws = request.workspace
        icp = services.require(ws, icp_id)
        d = _data(ScoreIn, request)
        hit("icp-score", str(ws.id), 60, 3600)
        version = _version_for(ws, icp, d.get("version_no"))
        count = services.score(ws, version, company_ids=d.get("company_ids"), method=d["method"],
                               actor=request.user)
        return Response({"scored": count, "method": d["method"], "version_id": str(version.id)})


class ICPScores(_Base):
    def get(self, request, workspace_id, icp_id):
        ws = request.workspace
        icp = services.require(ws, icp_id)
        number = request.query_params.get("version_no")
        version = _version_for(ws, icp, int(number) if number and number.isdigit() else None)
        return page(self, services.fit_scores(ws, version, request.query_params.get("method") or "rules"),
                    ScoreOut)


class ICPSeeds(_Base):
    @extend_schema(request=SeedsIn)
    def post(self, request, workspace_id, icp_id):
        icp = services.require(request.workspace, icp_id)
        with transaction.atomic():
            found = services.set_seeds(request.workspace, icp, _data(SeedsIn, request)["company_ids"])
            record(request.workspace, request.user, "icp.seeds_set", icp, {"count": len(found)}, request)
        return Response({"seeds": [{"id": str(c.id), "name": c.name} for c in found]})


class ICPPersonas(_Base):
    @extend_schema(request=PersonasIn)
    def put(self, request, workspace_id, icp_id):
        icp = services.require(request.workspace, icp_id)
        d = _data(PersonasIn, request)
        return Response({"personas": services.set_personas(request.workspace, icp, d["personas"], request.user)})


class ICPMarket(_Base):
    def get(self, request, workspace_id, icp_id):
        icp = services.require(request.workspace, icp_id)
        hit("market-preview", str(request.workspace.id), 120, 3600)
        return Response(services.market_preview(request.workspace, icp))


class ICPRefresh(_Base):
    def post(self, request, workspace_id, icp_id):
        icp = services.require(request.workspace, icp_id)
        hit("icp-generate", str(request.workspace.id), 30, 3600)
        return Response(services.refresh(request.workspace, icp, request.user))


class Lookalikes(_Base):
    action_permissions = {"POST": "icp.read"}  # read-only ranking

    @extend_schema(request=LookalikeIn)
    def post(self, request, workspace_id):
        ws = request.workspace
        d = _data(LookalikeIn, request)
        hit("lookalikes", str(ws.id), 120, 3600)
        icp = services.require(ws, d["icp_id"]) if d.get("icp_id") else None
        rows = services.lookalikes(ws, icp=icp, seed_company_ids=d.get("seed_company_ids") or (),
                                   method=d["method"], limit=d["limit"], filters=d.get("filters"))
        return Response([{"company": CompanyOut(c).data, "score": s, "contributions": why}
                         for c, s, why in rows])
