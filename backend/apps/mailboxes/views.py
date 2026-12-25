"""Mailbox and sending-domain endpoints (FR-MBX-01..09)."""
from django.conf import settings
from django.db import transaction
from django.http import HttpResponseRedirect
from drf_spectacular.utils import extend_schema
from rest_framework import serializers as drf
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.services import record
from shared import permissions
from shared.api import WorkspaceAPIView, page
from shared.db import workspace_context
from shared.errors import Forbidden, Invalid, NotFound
from shared.ratelimit import hit

from . import serializers as s
from . import services


def _valid(cls, request, **kw):
    serializer = cls(data=request.data, **kw)
    serializer.is_valid(raise_exception=True)
    return serializer.validated_data


def _one(request, mailbox, status=200):
    return Response(s.MailboxSerializer(mailbox, context={"request": request}).data, status=status)


class Base(WorkspaceAPIView):
    read_permission, write_permission = "mailboxes.read", "mailboxes.manage"


class Mailboxes(Base):
    def get(self, request, workspace_id):
        qs = services.queryset(request.workspace)
        if request.query_params.get("status"):
            qs = qs.filter(status=request.query_params["status"])
        if request.query_params.get("q"):
            qs = qs.filter(email__icontains=request.query_params["q"])
        return page(self, qs, s.MailboxSerializer)


class SandboxMailbox(Base):
    @extend_schema(request=s.SandboxIn)
    def post(self, request, workspace_id):
        d = _valid(s.SandboxIn, request)
        return _one(request, services.connect_sandbox(request.workspace, request.user, request=request, **d), 201)


class SMTPMailbox(Base):
    @extend_schema(request=s.SMTPIn)
    def post(self, request, workspace_id):
        hit("smtp-connect", str(request.workspace.id), 20, 3600)
        d = _valid(s.SMTPIn, request)
        return _one(request, services.connect_smtp(request.workspace, request.user, request=request, **d), 201)


class OAuthStart(Base):
    def post(self, request, workspace_id, provider):
        return Response({"authorization_url": services.oauth_start(request.workspace, request.user, provider)})


class OAuthCallback(APIView):
    """GET redirect target. The signed state names the workspace and must match the signed-in user."""

    def get(self, request):
        from apps.tenancy.services import get_workspace, role_of
        code, state = request.query_params.get("code"), request.query_params.get("state", "")
        data = services.read_state(state)
        if str(request.user.id) != data["u"]:
            raise Forbidden("This sign-in was started by a different user.")
        role = role_of(data["w"], request.user.id)
        workspace = get_workspace(data["w"])
        if role is None or workspace is None:
            raise NotFound()
        if not permissions.has(role, "mailboxes.manage"):
            raise Forbidden()
        target = f"{settings.PUBLIC_BASE_URL}/app/w/{workspace.id}/settings/mailboxes"
        if not code:
            return HttpResponseRedirect(f"{target}?error=authorization_declined")
        with workspace_context(workspace.id):
            services.oauth_complete(workspace, request.user, data, code, request)
        return HttpResponseRedirect(f"{target}?connected=1")


class MailboxDetail(Base):
    def get(self, request, workspace_id, mailbox_id):
        return _one(request, services.require(request.workspace, mailbox_id))

    @extend_schema(request=s.MailboxUpdate)
    def patch(self, request, workspace_id, mailbox_id):
        mailbox = services.require(request.workspace, mailbox_id)
        d = dict(_valid(s.MailboxUpdate, request, partial=True))
        return _one(request, services.update(request.workspace, mailbox, request.user, d, request))

    def delete(self, request, workspace_id, mailbox_id):
        services.disconnect(request.workspace, services.require(request.workspace, mailbox_id), request.user, request)
        return Response(status=204)


class RampQuery(drf.Serializer):
    days = drf.IntegerField(min_value=1, max_value=120, default=30)
    daily_limit = drf.IntegerField(min_value=1, max_value=services.MAX_DAILY_LIMIT, required=False)
    warmup_start = drf.IntegerField(min_value=1, max_value=services.MAX_DAILY_LIMIT, required=False)
    warmup_step = drf.IntegerField(min_value=0, max_value=500, required=False)


class MailboxRamp(Base):
    @extend_schema(parameters=[RampQuery])
    def get(self, request, workspace_id, mailbox_id):
        query = RampQuery(data=request.query_params.dict())
        query.is_valid(raise_exception=True)
        mailbox = services.require(request.workspace, mailbox_id)
        return Response(services.ramp_projection(mailbox, **query.validated_data))


class MailboxAction(Base):
    def post(self, request, workspace_id, mailbox_id, action):
        mailbox = services.require(request.workspace, mailbox_id)
        if action == "pause":
            services.pause(request.workspace, mailbox, "Paused by a team member.", request.user, request)
        elif action == "resume":
            services.resume(request.workspace, mailbox, request.user, request)
        elif action == "sync":
            from django.db import transaction
            from apps.inbox.services import sync_mailbox
            hit("mbx-sync", str(mailbox.id), 6, 60)
            ws_id, mailbox_id = request.workspace.id, mailbox.id
            transaction.on_commit(lambda: sync_mailbox(ws_id, mailbox_id))
        else:
            raise Invalid("Unknown action.")
        return _one(request, mailbox)


class Domains(Base):
    def get(self, request, workspace_id):
        return page(self, services.domains(request.workspace), s.DomainSerializer)

    @extend_schema(request=s.DomainIn)
    def post(self, request, workspace_id):
        d = _valid(s.DomainIn, request)
        row = services.add_domain(request.workspace, request.user, d["domain"], d["dkim_selector"], request)
        return Response(s.DomainSerializer(row).data, status=201)


class DomainCheck(Base):
    def post(self, request, workspace_id, domain_id):
        row = services.domains(request.workspace).filter(id=domain_id).first()
        if row is None:
            raise NotFound()
        hit("dns-check", str(row.id), 10, 60)
        return Response(s.DomainSerializer(services.check_domain(request.workspace, row, request.user, request)).data)


class DomainDetail(Base):
    def delete(self, request, workspace_id, domain_id):
        with transaction.atomic():
            row = services.domains(request.workspace).filter(id=domain_id).first()
            if row is None:
                raise NotFound()
            record(request.workspace, request.user, "domain.deleted", row, {"domain": row.domain}, request)
            row.delete()
        return Response(status=204)
