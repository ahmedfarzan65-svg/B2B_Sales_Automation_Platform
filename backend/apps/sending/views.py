"""Send log, metrics and the public open/click endpoints (FR-SND-06/09)."""
import base64

from django.core import signing
from django.http import HttpResponse, HttpResponseRedirect
from rest_framework import serializers
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from shared.api import WorkspaceAPIView, page
from shared.db import workspace_context
from shared.errors import NotFound, RuleFailed
from shared.ratelimit import client_ip, hit

from . import compose, services

PIXEL = base64.b64decode("R0lGODlhAQABAIAAAP///wAAACH5BAEAAAAALAAAAAABAAEAAAICRAEAOw==")


class JobRow(serializers.BaseSerializer):
    def to_representation(self, j):
        return {"id": str(j.id), "to_email": j.to_email, "subject": j.subject, "status": j.status,
                "block_reason": j.block_reason, "attempts": j.attempts, "variant": j.variant,
                "node_id": j.node_id, "scheduled_at": j.scheduled_at, "sent_at": j.sent_at,
                "mailbox": j.mailbox.email, "campaign_id": str(j.campaign_id) if j.campaign_id else None,
                "campaign_name": j.campaign.name if j.campaign_id else None}


class Sends(WorkspaceAPIView):
    read_permission = "campaigns.read"

    def get(self, request, workspace_id):
        qs = services.jobs(request.workspace)
        p = request.query_params
        if p.get("status"):
            qs = qs.filter(status=p["status"])
        if p.get("campaign_id"):
            qs = qs.filter(campaign_id=serializers.UUIDField().to_internal_value(p["campaign_id"]))
        if p.get("q"):
            qs = qs.filter(to_email__icontains=p["q"])
        return page(self, qs, JobRow)


class SendRetry(WorkspaceAPIView):
    """A person may re-queue a failed or uncertain send after checking it; the worker never does."""
    write_permission = "campaigns.send"

    def post(self, request, workspace_id, job_id):
        from apps.audit.services import record
        job = services.get_job(request.workspace, job_id)
        if job is None:
            raise NotFound()
        if job.status not in ("failed", "uncertain"):
            raise RuleFailed("Only failed or uncertain sends can be queued again.")
        if request.data.get("confirm_not_delivered") is not True:
            raise RuleFailed("Confirm that the message was not delivered.")
        from django.utils import timezone
        job.status, job.scheduled_at, job.block_reason = "pending", timezone.now(), ""
        job.save(update_fields=["status", "scheduled_at", "block_reason"])
        if job.enrollment_id:
            from apps.campaigns.services import reopen_enrollment
            reopen_enrollment(request.workspace, job.enrollment_id)
        record(request.workspace, request.user, "email.requeued", job, {"to": job.to_email}, request)
        return Response(JobRow(job).data)


class Metrics(WorkspaceAPIView):
    read_permission = "campaigns.read"

    def get(self, request, workspace_id):
        cid = request.query_params.get("campaign_id")
        if cid:
            cid = serializers.UUIDField().to_internal_value(cid)
        return Response(services.metrics(request.workspace, campaign_id=cid))


class Public(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def track(self, request, token, kind):
        hit("track", client_ip(request), 600, 60)
        data = compose.read_track_token(token)
        with workspace_context(data["w"]):
            from apps.tenancy.services import get_workspace
            ws = get_workspace(data["w"])
            job = services.get_job(ws, data["j"]) if ws else None
            if job is not None:
                services.record_event(ws, job, kind, {"url": data["u"]} if data["u"] else {})
        return data


class OpenPixel(Public):
    def get(self, request, token):
        try:
            self.track(request, token, "open")
        except signing.BadSignature:
            raise NotFound()
        return HttpResponse(PIXEL, content_type="image/gif", headers={"Cache-Control": "no-store"})


class ClickRedirect(Public):
    def get(self, request, token):
        try:
            data = self.track(request, token, "click")  # the target URL is signed: no open redirect
        except signing.BadSignature:
            raise NotFound()
        if not data["u"].startswith(("http://", "https://")):
            raise NotFound()
        return HttpResponseRedirect(data["u"])
