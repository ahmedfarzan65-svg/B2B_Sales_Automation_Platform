"""Analytics API (FR-ANA-01..05)."""
from django.http import HttpResponse
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.response import Response

from shared.api import WorkspaceAPIView
from shared.ratelimit import hit

from . import services


class Query(serializers.Serializer):
    days = serializers.IntegerField(min_value=1, max_value=365, default=30)
    by = serializers.ChoiceField(services.DIMENSIONS, default="mailbox")
    report = serializers.ChoiceField(services.REPORTS, default="campaigns")
    other_cost = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=0, default=0)


class WidgetIn(serializers.Serializer):
    id = serializers.ChoiceField(list(services.WIDGETS))
    size = serializers.ChoiceField(services.SIZES, default="medium")
    hidden = serializers.BooleanField(default=False)


class LayoutIn(serializers.Serializer):
    widgets = WidgetIn(many=True, max_length=len(services.WIDGETS))


class Base(WorkspaceAPIView):
    action_permissions = {"GET": "analytics.read"}

    def params(self):
        q = Query(data=self.request.query_params.dict())
        q.is_valid(raise_exception=True)
        return q.validated_data


class Overview(Base):
    def get(self, request, workspace_id):
        return Response(services.overview(request.workspace))


class Campaigns(Base):
    @extend_schema(parameters=[Query])
    def get(self, request, workspace_id):
        return Response(services.campaigns(request.workspace, self.params()["days"]))


class Funnel(Base):
    def get(self, request, workspace_id):
        return Response(services.funnel(request.workspace))


class Breakdowns(Base):
    @extend_schema(parameters=[Query])
    def get(self, request, workspace_id):
        return Response(services.breakdown(request.workspace, self.params()["by"]))


class Experiments(Base):
    def get(self, request, workspace_id):
        return Response(services.experiments(request.workspace))


class UnitCosts(Base):
    @extend_schema(parameters=[Query])
    def get(self, request, workspace_id):
        p = self.params()
        return Response(services.unit_costs(request.workspace, p["days"], p["other_cost"]))


class Export(Base):
    action_permissions = {"GET": "analytics.export"}

    @extend_schema(parameters=[Query])
    def get(self, request, workspace_id):
        from apps.audit.services import record
        hit("export", str(request.user.id), 30, 3600)
        p = self.params()
        body = services.export_csv(request.workspace, p["report"], p["by"], p["days"])
        record(request.workspace, request.user, "analytics.exported", metadata={"report": p["report"]},
               request=request)
        response = HttpResponse(body, content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="{p["report"]}-{timezone.now():%Y-%m-%d}.csv"'
        return response


class Dashboard(Base):
    action_permissions = {"GET": "analytics.read", "PUT": "analytics.read"}

    def get(self, request, workspace_id):
        return Response({"widgets": services.layout(request.workspace, request.user),
                         "catalogue": [{"id": k, "label": v} for k, v in services.WIDGETS.items()]})

    @extend_schema(request=LayoutIn)
    def put(self, request, workspace_id):
        s = LayoutIn(data=request.data)
        s.is_valid(raise_exception=True)
        return Response({"widgets": services.save_layout(request.workspace, request.user,
                                                         s.validated_data["widgets"])})
