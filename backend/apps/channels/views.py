"""Consent, SMS, manual channel tasks and the Twilio webhook (FR-CHN-01..08)."""
import uuid

from django.conf import settings
from django.db import transaction
from django.http import HttpResponse
from django.utils.html import escape
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.parsers import FormParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.services import record
from shared.api import WorkspaceAPIView, page
from shared.db import workspace_context
from shared.errors import Forbidden
from shared.ratelimit import client_ip, hit

from . import services


class ConsentIn(serializers.Serializer):
    channel = serializers.ChoiceField(services.CHANNELS)
    status = serializers.ChoiceField(["granted", "denied", "revoked"])
    source = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")


class SMSIn(serializers.Serializer):
    contact_id = serializers.UUIDField()
    body = serializers.CharField(max_length=1400)
    idempotency_key = serializers.CharField(max_length=80, required=False)


class TaskIn(serializers.Serializer):
    contact_id = serializers.UUIDField()
    channel = serializers.ChoiceField(["linkedin", "call"])
    title = serializers.CharField(max_length=200)
    notes = serializers.CharField(max_length=2000, required=False, allow_blank=True, default="")
    due_at = serializers.DateTimeField(required=False)


class NoteIn(serializers.Serializer):
    contact_id = serializers.UUIDField()
    channel = serializers.ChoiceField(["linkedin", "call", "sms", "email"])
    note = serializers.CharField(max_length=2000)


def _valid(cls, request):
    s = cls(data=request.data)
    s.is_valid(raise_exception=True)
    return s.validated_data


class Base(WorkspaceAPIView):
    read_permission, write_permission = "channels.read", "channels.write"


class Consent(Base):
    def get(self, request, workspace_id, contact_id):
        services.require_contact(request.workspace, contact_id)
        return Response(services.consents(request.workspace, contact_id))

    @extend_schema(request=ConsentIn)
    def post(self, request, workspace_id, contact_id):
        d = _valid(ConsentIn, request)
        contact = services.require_contact(request.workspace, contact_id)
        services.set_consent(request.workspace, contact, d["channel"], d["status"], d["source"], request.user)
        return Response(services.consents(request.workspace, contact_id))


class ConsentOut(serializers.Serializer):
    id = serializers.UUIDField()
    contact_id = serializers.UUIDField()
    contact_name = serializers.SerializerMethodField()
    contact_email = serializers.EmailField(source="contact.email", allow_null=True)
    channel = serializers.CharField()
    status = serializers.CharField(source="consent_status")
    source = serializers.CharField()
    captured_at = serializers.DateTimeField()
    revoked_at = serializers.DateTimeField(allow_null=True)

    def get_contact_name(self, obj) -> str:
        return f"{obj.contact.first_name} {obj.contact.last_name}".strip()


class ConsentList(Base):
    """Workspace-wide consent register (FR-CHN-01, FR-CMP-05)."""

    @extend_schema(responses=ConsentOut(many=True))
    def get(self, request, workspace_id):
        return page(self, services.consent_list(request.workspace, request.query_params.dict()), ConsentOut)


class ChannelLog(Base):
    def get(self, request, workspace_id, contact_id):
        services.require_contact(request.workspace, contact_id)
        return Response(services.activity_log(request.workspace, contact_id))


class SMSSend(Base):
    @extend_schema(request=SMSIn)
    def post(self, request, workspace_id):
        d = _valid(SMSIn, request)
        hit("sms", str(request.workspace.id), 120, 3600)
        contact = services.require_contact(request.workspace, d["contact_id"])
        key = f"manual:{d.get('idempotency_key') or uuid.uuid4().hex}"
        sms = services.send_now(request.workspace, contact, d["body"], key)
        ws_id, sms_id = request.workspace.id, sms.id
        transaction.on_commit(lambda: services.deliver(ws_id, sms_id))
        return Response({"id": str(sms.id), "status": sms.status}, status=202)


class ChannelTasks(Base):
    @extend_schema(request=TaskIn)
    def post(self, request, workspace_id):
        from apps.crm.services import create_task
        d = _valid(TaskIn, request)
        services.require_contact(request.workspace, d["contact_id"])
        task = create_task(request.workspace, title=d["title"], kind=d["channel"], contact_id=d["contact_id"],
                           assignee_id=request.user.id, due_at=d.get("due_at"), notes=d["notes"])
        record(request.workspace, request.user, "task.created", task, {"kind": d["channel"]}, request)
        return Response({"task_id": str(task.id), "kind": d["channel"], "title": d["title"]}, status=201)


class ChannelNote(Base):
    """FR-CHN-08: what happened on a completed LinkedIn or call task."""

    @extend_schema(request=NoteIn)
    def post(self, request, workspace_id):
        from apps.crm.services import log_activity
        d = _valid(NoteIn, request)
        services.require_contact(request.workspace, d["contact_id"])
        log_activity(request.workspace.id, "contact", d["contact_id"], f"{d['channel']}.note", d["note"][:200],
                     {"note": d["note"]}, actor=request.user)
        record(request.workspace, request.user, "channel.note_added",
               metadata={"contact_id": str(d["contact_id"]), "channel": d["channel"]}, request=request)
        return Response({"saved": True}, status=201)


class TwilioInbound(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    parser_classes = [FormParser]

    def post(self, request, ws_id):
        from apps.enrichment.services import get_credential
        from apps.tenancy.services import get_workspace
        hit("twilio", client_ip(request), 600, 60)
        params = {k: request.data[k] for k in request.data}
        with workspace_context(ws_id):
            ws = get_workspace(ws_id)
            credential = get_credential(ws, "twilio") if ws else None
            url = f"{settings.PUBLIC_BASE_URL}{request.get_full_path()}"
            if not credential or not services.valid_twilio_signature(
                    credential[0], url, params, request.headers.get("X-Twilio-Signature")):
                raise Forbidden("Invalid signature.")
            reply = services.handle_inbound(ws, params.get("From", ""), params.get("Body", ""),
                                            params.get("MessageSid", ""))
        message = f"<Message>{escape(reply)}</Message>" if reply else ""
        return HttpResponse(f'<?xml version="1.0" encoding="UTF-8"?><Response>{message}</Response>',
                            content_type="text/xml")
