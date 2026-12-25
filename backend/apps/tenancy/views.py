import csv
import zoneinfo

from django.http import FileResponse, HttpResponse
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from django.utils import timezone

from apps.audit.services import query as audit_query, record
from apps.billing.services import usage_summary
from shared import permissions
from shared.api import WorkspaceAPIView, page
from shared.errors import Invalid, NotFound
from shared.ratelimit import client_ip, hit

from . import export, services
from .models import Notification, Workspace, WorkspaceInvitation, WorkspaceMembership


class WorkspaceSerializer(serializers.ModelSerializer):
    class Meta:
        model = Workspace
        fields = ["id", "name", "slug", "workspace_type", "company_website", "timezone", "default_send_window",
                  "postal_address", "sender_identity", "retention_days", "session_idle_minutes",
                  "autonomy_tier", "autonomous_enabled", "status", "created_at"]
        read_only_fields = ["id", "slug", "status", "created_at"]
        extra_kwargs = {"retention_days": {"min_value": 30, "max_value": 3650},
                        "session_idle_minutes": {"min_value": 5, "max_value": 1440}}

    def validate_timezone(self, value):
        if value not in zoneinfo.available_timezones():
            raise serializers.ValidationError("Unknown timezone.")
        return value

    def validate_default_send_window(self, value):
        from shared.windows import validate_window
        return validate_window(value)


class CreateWorkspaceIn(serializers.Serializer):
    name = serializers.CharField(max_length=120)
    workspace_type = serializers.ChoiceField(["sales_team", "agency_client", "individual"], default="sales_team")
    company_website = serializers.URLField(required=False, allow_blank=True, default="")
    timezone = serializers.CharField(max_length=64, default="UTC")


class InviteIn(serializers.Serializer):
    email = serializers.EmailField()
    role = serializers.ChoiceField(permissions.ROLES)


class RoleIn(serializers.Serializer):
    role = serializers.ChoiceField(permissions.ROLES)


def _data(cls, request, **kw):
    s = cls(data=request.data, **kw)
    s.is_valid(raise_exception=True)
    return s.validated_data


def workspace_payload(workspace, role):
    return {**WorkspaceSerializer(workspace).data, "current_user_role": role,
            "permissions": sorted(permissions.MATRIX[role])}


class Workspaces(APIView):
    def get(self, request):
        return Response([workspace_payload(m.workspace, m.role) for m in services.workspaces_for(request.user)])

    @extend_schema(request=CreateWorkspaceIn)
    def post(self, request):
        d = _data(CreateWorkspaceIn, request)
        if d["timezone"] not in zoneinfo.available_timezones():
            raise Invalid("Unknown timezone.")
        hit("ws-create", str(request.user.id), 10, 3600)
        ws = services.create_workspace(request.user, name=d["name"], workspace_type=d["workspace_type"],
                                       company_website=d["company_website"], timezone_name=d["timezone"])
        return Response(workspace_payload(ws, permissions.OWNER), status=201)


class WorkspaceDetail(WorkspaceAPIView):
    read_permission, write_permission = "workspace.read", "workspace.configure"
    action_permissions = {"DELETE": "workspace.delete"}

    def get(self, request, workspace_id):
        return Response(workspace_payload(request.workspace, request.membership.role))

    @extend_schema(request=WorkspaceSerializer)
    def patch(self, request, workspace_id):
        s = WorkspaceSerializer(request.workspace, data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        s.save()
        record(request.workspace, request.user, "workspace.updated", request.workspace,
               {"fields": sorted(s.validated_data)}, request)
        return Response(workspace_payload(request.workspace, request.membership.role))

    def delete(self, request, workspace_id):
        if request.data.get("confirm_name") != request.workspace.name:
            raise Invalid("Type the workspace name to confirm deletion.")
        ws = request.workspace
        ws.status, ws.deleted_at = "deleted", timezone.now()
        ws.save(update_fields=["status", "deleted_at"])
        record(ws, request.user, "workspace.deleted", ws, request=request)
        return Response(status=204)


class SwitchContext(WorkspaceAPIView):
    action_permissions = {"POST": "workspace.read"}

    def post(self, request, workspace_id):
        request._request.session["active_workspace"] = str(workspace_id)
        return Response(workspace_payload(request.workspace, request.membership.role))


class Members(WorkspaceAPIView):
    read_permission = "members.read"

    def get(self, request, workspace_id):
        rows = (WorkspaceMembership.objects.filter(workspace=request.workspace, status="active")
                .select_related("user").order_by("created_at"))
        can_manage = request.membership.can("members.manage")
        invites = WorkspaceInvitation.objects.filter(
            workspace=request.workspace, status="pending", expires_at__gt=timezone.now()) if can_manage else []
        return Response({
            "members": [{"id": str(m.id), "user_id": str(m.user_id), "name": m.user.full_name,
                         "email": m.user.email, "role": m.role, "joined_at": m.created_at} for m in rows],
            "invitations": [{"id": str(i.id), "email": i.email, "role": i.role, "expires_at": i.expires_at}
                            for i in invites]})


class Invitations(WorkspaceAPIView):
    write_permission = "members.manage"

    @extend_schema(request=InviteIn)
    def post(self, request, workspace_id):
        d = _data(InviteIn, request)
        hit("invite", str(request.user.id), 30, 3600)
        inv, token = services.invite(request.workspace, request.user, request.membership.role,
                                     d["email"], d["role"])
        body = {"invitation_id": str(inv.id), "email": inv.email, "role": inv.role, "expires_at": inv.expires_at}
        from django.conf import settings
        if settings.DEBUG and not settings.SMTP_HOST:
            body["dev_token"] = token
        return Response(body, status=202)


class InvitationDetail(WorkspaceAPIView):
    write_permission = "members.manage"

    def delete(self, request, workspace_id, invitation_id):
        n = WorkspaceInvitation.objects.filter(workspace=request.workspace, id=invitation_id,
                                               status="pending").update(status="revoked")
        if not n:
            raise NotFound()
        record(request.workspace, request.user, "member.invitation_revoked", request=request,
               metadata={"invitation_id": str(invitation_id)})
        return Response(status=204)


class MemberDetail(WorkspaceAPIView):
    write_permission = "members.manage"

    @extend_schema(request=RoleIn)
    def patch(self, request, workspace_id, member_id):
        m = services.change_role(request.workspace, request.user, request.membership.role, member_id,
                                 _data(RoleIn, request)["role"])
        return Response({"id": str(m.id), "role": m.role})

    def delete(self, request, workspace_id, member_id):
        services.remove_member(request.workspace, request.user, request.membership.role, member_id)
        return Response(status=204)


class InvitationLookup(APIView):
    permission_classes = [AllowAny]

    def get(self, request, token):
        hit("invite-lookup", client_ip(request), 20, 60)
        inv = services.find_invitation(token)
        return Response({"email": inv.email, "role": inv.role, "workspace_name": inv.workspace.name,
                         "invited_by": inv.invited_by.full_name})


class InvitationAccept(APIView):
    def post(self, request, token):
        ws = services.accept_invitation(token, request.user)
        return Response({"workspace_id": str(ws.id), "name": ws.name})


def _audit_row(e):
    return {"id": str(e.id), "action": e.action, "actor": e.actor.email if e.actor else e.actor_type,
            "actor_type": e.actor_type, "target_type": e.target_type, "target_id": e.target_id,
            "metadata": e.metadata, "occurred_at": e.created_at}


class AuditRow(serializers.BaseSerializer):
    def to_representation(self, obj):
        return _audit_row(obj)


class AuditLog(WorkspaceAPIView):
    read_permission = "audit.read"

    def get(self, request, workspace_id):
        return page(self, audit_query(request.workspace, request.query_params.get("action")), AuditRow)


class AuditExport(WorkspaceAPIView):
    read_permission = "audit.export"

    def get(self, request, workspace_id):
        from shared.csvsafe import cell
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="audit-log.csv"'
        out = csv.writer(response)
        out.writerow(["occurred_at", "actor", "action", "target_type", "target_id"])
        for e in audit_query(request.workspace)[:50000]:
            row = _audit_row(e)
            out.writerow([cell(row[k]) for k in ("occurred_at", "actor", "action", "target_type", "target_id")])
        record(request.workspace, request.user, "audit.exported", request=request)
        return response


class Usage(WorkspaceAPIView):
    read_permission = "usage.read"

    def get(self, request, workspace_id):
        return Response(usage_summary(request.workspace))


class Export(WorkspaceAPIView):
    """A GET, so a suspended workspace can still take its data out."""
    read_permission = "workspace.export"

    @extend_schema(responses={(200, "application/zip"): bytes})
    def get(self, request, workspace_id):
        hit("export", str(request.workspace.id), 5, 3600)
        stream, counts = export.build(request.workspace)
        record(request.workspace, request.user, "workspace.exported", request.workspace,
               {"records": sum(counts.values())}, request)
        return FileResponse(stream, as_attachment=True, content_type="application/zip",
                            filename=f"{request.workspace.slug}-export-{timezone.now():%Y-%m-%d}.zip")


class Notifications(WorkspaceAPIView):
    action_permissions = {"GET": "workspace.read", "POST": "workspace.read"}

    def _qs(self, request):
        from django.db.models import Q
        return Notification.objects.filter(Q(user=None) | Q(user=request.user), workspace=request.workspace)

    def get(self, request, workspace_id):
        qs = self._qs(request)
        return Response({"unread": qs.filter(read_at=None).count(), "items": [
            {"id": str(n.id), "kind": n.kind, "title": n.title, "body": n.body, "link": n.link,
             "read": n.read_at is not None, "created_at": n.created_at} for n in qs[:30]]})

    def post(self, request, workspace_id):
        self._qs(request).filter(read_at=None).update(read_at=timezone.now())
        return Response({"unread": 0})
