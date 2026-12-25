"""Internal staff API under /api/v1/platform/. A separate realm from workspace RBAC (FR-ADM-01..06)."""
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from shared.api import page
from shared.errors import Forbidden, Invalid, NotFound

from . import console, directory, services

SAFE = ("GET", "HEAD", "OPTIONS")


class IsPlatformStaff(IsAuthenticated):
    def has_permission(self, request, view):
        if not super().has_permission(request, view):
            return False
        # Unknown to everyone else: the console does not advertise itself. API keys never qualify.
        if getattr(request, "api_key", None) is not None or not services.is_staff(request.user):
            raise NotFound()
        if (request.method not in SAFE and view.write_role == "admin"
                and request.user.staff.staff_role != "admin"):
            raise Forbidden("This action needs a platform administrator.")
        return True


class Base(APIView):
    permission_classes = [IsPlatformStaff]
    write_role = "admin"

    def data(self, cls):
        ser = cls(data=self.request.data)
        ser.is_valid(raise_exception=True)
        return ser.validated_data


class ReasonIn(serializers.Serializer):
    reason = serializers.CharField(max_length=200)


class FlagIn(serializers.Serializer):
    workspace_id = serializers.UUIDField()
    key = serializers.SlugField(max_length=60)
    enabled = serializers.BooleanField()


class KillIn(serializers.Serializer):
    active = serializers.BooleanField()
    reason = serializers.CharField(max_length=200, allow_blank=True, default="")


class RetryIn(serializers.Serializer):
    kind = serializers.ChoiceField(["outbox", "webhook", "strategist"])
    workspace_id = serializers.UUIDField()


class ReviewIn(serializers.Serializer):
    workspace_id = serializers.UUIDField()
    status = serializers.ChoiceField(["open", "cleared", "actioned"])


class Me(Base):
    def get(self, request):
        return Response({"staff_role": request.user.staff.staff_role})


class _Rows(serializers.BaseSerializer):
    def to_representation(self, workspace):
        return console.workspace_row(workspace)


class Workspaces(Base):
    def get(self, request):
        qs = directory.workspaces().order_by("-created_at")
        if request.query_params.get("q"):
            qs = qs.filter(name__icontains=request.query_params["q"])
        if request.query_params.get("status"):
            qs = qs.filter(status=request.query_params["status"])
        return page(self, qs, _Rows)


class WorkspaceDetail(Base):
    def get(self, request, workspace_id):
        workspace = console.get_workspace(workspace_id)
        return Response({**console.workspace_row(workspace), "flags": services.feature_flags(workspace.id)})


class Suspend(Base):
    @extend_schema(request=ReasonIn)
    def post(self, request, workspace_id, action):
        if action not in ("suspend", "reactivate"):
            raise NotFound()
        reason = self.data(ReasonIn)["reason"]
        workspace = console.set_suspended(workspace_id, action == "suspend", reason, request.user)
        return Response(console.workspace_row(workspace))


class Flags(Base):
    def get(self, request):
        workspace_id = request.query_params.get("workspace_id")
        if workspace_id:
            workspace_id = console.get_workspace(serializers.UUIDField().to_internal_value(workspace_id)).id
        return Response(services.feature_flags(workspace_id))

    @extend_schema(request=FlagIn)
    def patch(self, request):
        d = self.data(FlagIn)
        workspace = console.get_workspace(d["workspace_id"])
        services.set_feature(workspace, d["key"], d["enabled"])
        console._audit(None, request.user, "platform.feature_flag.set",
                       {"workspace_id": str(workspace.id), "key": d["key"], "enabled": d["enabled"]})
        return Response({"workspace_id": str(workspace.id), "key": d["key"], "enabled": d["enabled"]})


class Health(Base):
    def get(self, request):
        return Response(console.health())


class FailedJobs(Base):
    def get(self, request):
        return Response(console.failed_jobs())


class RetryJob(Base):
    write_role = "operator"

    @extend_schema(request=RetryIn)
    def post(self, request, job_id):
        d = self.data(RetryIn)
        console.retry_job(job_id, d["kind"], d["workspace_id"], request.user)
        return Response({"id": str(job_id), "status": "queued"}, status=202)


class Alerts(Base):
    def get(self, request):
        rows = console.alerts(request.query_params.get("status") != "all")
        return Response([{"id": str(a.id), "workspace_id": str(a.workspace_id) if a.workspace_id else None,
                          "source": a.source, "message": a.message, "created_at": a.created_at,
                          "resolved_at": a.resolved_at} for a in rows])


class ResolveAlert(Base):
    write_role = "operator"

    @extend_schema(request=None)
    def post(self, request, alert_id):
        console.resolve_alert(alert_id)
        return Response({"id": str(alert_id), "status": "resolved"})


class KillSwitch(Base):
    def get(self, request):
        return Response(services.kill_switch_state())

    @extend_schema(request=KillIn)
    def post(self, request):
        d = self.data(KillIn)
        if d["active"] and not d["reason"]:
            raise Invalid("Give a reason for stopping all sends and strategist actions.")
        services.set_kill_switch(d["active"], d["reason"], request.user)
        return Response(services.kill_switch_state())


class AbuseFlags(Base):
    def get(self, request):
        status = request.query_params.get("status", "open")
        return Response(console.abuse_flags("" if status == "all" else status))


class AbuseFlagDetail(Base):
    write_role = "operator"

    @extend_schema(request=ReviewIn)
    def patch(self, request, flag_id):
        d = self.data(ReviewIn)
        console.review_abuse_flag(flag_id, d["workspace_id"], d["status"], request.user)
        return Response({"id": str(flag_id), "status": d["status"]})
