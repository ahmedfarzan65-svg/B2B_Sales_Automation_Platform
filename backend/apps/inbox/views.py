"""Unified inbox, review queue and canned replies (FR-INB-01..09)."""
from django.conf import settings
from django.db import transaction
from django.db.models import Exists, OuterRef, Q
from django.utils import timezone
from django.utils.dateparse import parse_date
from drf_spectacular.utils import extend_schema
from rest_framework import serializers as drf
from rest_framework.response import Response

from shared.api import WorkspaceAPIView, WorkspaceViewSet, page
from shared.errors import Invalid, NotFound
from shared.ratelimit import hit

from . import serializers as s
from . import services
from .models import CannedReply, EmailMessage


def _valid(cls, request):
    serializer = cls(data=request.data)
    serializer.is_valid(raise_exception=True)
    return serializer.validated_data


def _uuid(value):
    return drf.UUIDField().to_internal_value(value)


def filtered(ws, user, params):
    """FR-INB-07: sender, contact, text and date search."""
    qs = services.queryset(ws)
    view = params.get("view", "open")
    now = timezone.now()
    if view == "snoozed":
        qs = qs.filter(snoozed_until__gt=now)
    elif view != "all":
        qs = qs.filter(Q(snoozed_until=None) | Q(snoozed_until__lte=now))
    if params.get("mailbox_id"):
        qs = qs.filter(mailbox_id=_uuid(params["mailbox_id"]))
    if params.get("contact_id"):
        qs = qs.filter(contact_id=_uuid(params["contact_id"]))
    if params.get("classification"):
        qs = qs.filter(classification=params["classification"])
    if params.get("assignee") == "me":
        qs = qs.filter(assignee=user)
    elif params.get("assignee") == "none":
        qs = qs.filter(assignee=None)
    elif params.get("assignee"):
        qs = qs.filter(assignee_id=_uuid(params["assignee"]))
    for flag in ("unread", "needs_review"):
        if params.get(flag) in ("true", "false"):
            qs = qs.filter(**{flag: params[flag] == "true"})
    for key, lookup in (("date_from", "last_message_at__date__gte"), ("date_to", "last_message_at__date__lte")):
        if params.get(key):
            try:
                day = parse_date(params[key])
            except ValueError:
                day = None
            if day is None:
                raise Invalid("Dates look like 2027-01-31.")
            qs = qs.filter(**{lookup: day})
    q = (params.get("q") or "").strip()
    if q:
        text = EmailMessage.objects.filter(thread=OuterRef("pk")).filter(
            Q(body_text__icontains=q) | Q(from_email__icontains=q))
        qs = qs.filter(Q(subject__icontains=q) | Q(contact__first_name__icontains=q)
                       | Q(contact__last_name__icontains=q) | Q(contact__email__icontains=q) | Exists(text))
    return qs


class Base(WorkspaceAPIView):
    read_permission, write_permission = "inbox.read", "inbox.write"


class Threads(Base):
    def get(self, request, workspace_id):
        return page(self, filtered(request.workspace, request.user, request.query_params), s.ThreadRow)


class Counts(Base):
    def get(self, request, workspace_id):
        return Response({"unread": services.unread_count(request.workspace),
                         "review": services.review_count(request.workspace)})


class ThreadDetail(Base):
    def get(self, request, workspace_id, thread_id):
        thread = services.require(request.workspace, thread_id)
        if thread.unread and request.membership.can("inbox.write"):
            thread.unread = False
            thread.save(update_fields=["unread"])
        return Response({**s.ThreadRow(thread).data, "messages": [
            {"id": str(m.id), "direction": m.direction, "from_email": m.from_email, "to_emails": m.to_emails,
             "subject": m.subject, "body_text": m.body_text, "received_at": m.received_at,
             "message_id": m.message_id_header} for m in services.messages(thread)]})


class ThreadReply(Base):
    @extend_schema(request=s.ReplyIn)
    def post(self, request, workspace_id, thread_id):
        d = _valid(s.ReplyIn, request)
        job = services.reply(request.workspace, services.require(request.workspace, thread_id), request.user,
                             d["body"], d.get("idempotency_key"))
        from apps.sending.services import process_job
        ws_id, job_id = request.workspace.id, job.id
        transaction.on_commit(lambda: process_job(ws_id, job_id))
        return Response({"send_job_id": str(job.id), "status": job.status}, status=202)


class ThreadDraft(Base):
    """A suggestion only: nothing is queued or sent."""

    @extend_schema(request=None)
    def post(self, request, workspace_id, thread_id):
        thread = services.require(request.workspace, thread_id)
        hit("reply-draft", str(request.workspace.id), 60, 3600)
        return Response(services.draft_reply(request.workspace, thread, request.user))


class ThreadAssign(Base):
    @extend_schema(request=s.AssignIn)
    def post(self, request, workspace_id, thread_id):
        d = _valid(s.AssignIn, request)
        thread = services.require(request.workspace, thread_id)
        services.assign(request.workspace, thread, d["user_id"], request.user)
        return Response(s.ThreadRow(services.require(request.workspace, thread_id)).data)


class ThreadReview(WorkspaceAPIView):
    write_permission = "inbox.review"

    @extend_schema(request=s.ReviewIn)
    def post(self, request, workspace_id, thread_id):
        thread = services.require(request.workspace, thread_id)
        services.review(request.workspace, thread, _valid(s.ReviewIn, request)["label"], request.user)
        return Response(s.ThreadRow(thread).data)


class ThreadSnooze(Base):
    @extend_schema(request=s.SnoozeIn)
    def post(self, request, workspace_id, thread_id):
        thread = services.require(request.workspace, thread_id)
        services.snooze(thread, _valid(s.SnoozeIn, request)["until"])
        return Response(s.ThreadRow(thread).data)


class CannedReplies(WorkspaceViewSet):
    queryset = CannedReply.objects.all().order_by("name")
    serializer_class = s.CannedSerializer
    read_permission, write_permission = "inbox.read", "inbox.write"
    audit_name = "canned_reply"


class Simulate(Base):
    """Only exists for local development and tests."""

    @extend_schema(request=s.SimulateIn)
    def post(self, request, workspace_id):
        if not (settings.DEBUG or settings.TESTING):
            raise NotFound()
        from apps.sending.services import get_job
        d = _valid(s.SimulateIn, request)
        job = get_job(request.workspace, d["send_job_id"])
        if job is None or job.status != "sent":
            raise NotFound("Choose a message that was sent.")
        return Response(services.simulate_inbound(request.workspace, job, d["kind"], d["body"]))
