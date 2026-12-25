"""Model selection and request traces (FR-AI-10, FR-AI-12)."""
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.response import Response

from apps.audit.services import record
from apps.enrichment.services import get_credential
from shared.api import WorkspaceAPIView, page
from shared.ratelimit import hit

from . import services
from .models import AITrace


class ConfigIn(serializers.Serializer):
    provider = serializers.ChoiceField(services.PROVIDERS, required=False)
    model = serializers.CharField(max_length=80, required=False)
    token_cap_per_run = serializers.IntegerField(min_value=1000, max_value=1_000_000, required=False)


class TraceOut(serializers.ModelSerializer):
    cost = serializers.FloatField()

    class Meta:
        model = AITrace
        fields = ["id", "run_id", "purpose", "provider", "model", "input_tokens", "output_tokens", "cost",
                  "latency_ms", "status", "error", "prompt_version", "created_at"]


def _payload(ws):
    c = services.get_config(ws)
    return {"provider": c.provider, "model": c.model, "token_cap_per_run": c.token_cap_per_run,
            "providers": [{"provider": p, "default_model": services.DEFAULT_MODELS[p],
                           "key_stored": p == "local" or get_credential(ws, p) is not None}
                          for p in services.PROVIDERS]}


class Config(WorkspaceAPIView):
    read_permission, write_permission = "usage.read", "providers.manage"

    def get(self, request, workspace_id):
        return Response(_payload(request.workspace))

    @extend_schema(request=ConfigIn)
    def patch(self, request, workspace_id):
        s = ConfigIn(data=request.data)
        s.is_valid(raise_exception=True)
        row = services.set_config(request.workspace, **s.validated_data)
        record(request.workspace, request.user, "ai.config_updated", row, dict(s.validated_data), request)
        return Response(_payload(request.workspace))


class Test(WorkspaceAPIView):
    write_permission = "providers.manage"

    def post(self, request, workspace_id):
        hit("ai-test", str(request.workspace.id), 20, 3600)
        return Response(services.test_connection(request.workspace))


class Traces(WorkspaceAPIView):
    read_permission = "usage.read"

    def get(self, request, workspace_id):
        qs = AITrace.objects.filter(workspace=request.workspace).order_by("-created_at")
        for key in ("purpose", "status"):
            if value := request.query_params.get(key):
                qs = qs.filter(**{key: value})
        return page(self, qs, TraceOut)
