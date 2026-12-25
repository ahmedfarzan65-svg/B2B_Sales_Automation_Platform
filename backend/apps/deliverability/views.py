"""Health, policy, throttle/pause and seed placement tests (FR-DLV-01..07)."""
from decimal import Decimal

from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.response import Response

from shared.api import WorkspaceAPIView
from shared.errors import Invalid, NotFound
from shared.ratelimit import hit

from . import services


class PolicyIn(serializers.Serializer):
    max_complaint_rate = serializers.DecimalField(max_digits=6, decimal_places=5, required=False)
    max_bounce_rate = serializers.DecimalField(max_digits=6, decimal_places=5, required=False,
                                               min_value=Decimal("0.001"), max_value=Decimal("0.5"))
    min_health_score = serializers.DecimalField(max_digits=5, decimal_places=2, required=False,
                                                min_value=Decimal(0), max_value=Decimal(100))
    min_sample = serializers.IntegerField(min_value=1, max_value=100000, required=False)


class ActionIn(serializers.Serializer):
    action = serializers.ChoiceField(["pause", "resume", "throttle"])
    reason = serializers.CharField(max_length=200, required=False, default="Paused by a team member.")


class PlacementIn(serializers.Serializer):
    mailbox_id = serializers.UUIDField()
    seeds = serializers.ListField(child=serializers.EmailField(), min_length=1, max_length=5)
    subject = serializers.CharField(max_length=200)
    body = serializers.CharField(max_length=10000)


def _policy(row):
    return PolicyIn(row).data


class Base(WorkspaceAPIView):
    read_permission, write_permission = "deliverability.read", "deliverability.manage"


class Overview(Base):
    def get(self, request, workspace_id):
        from apps.mailboxes.services import domains, health_summary
        from apps.sending.services import daily_series, metrics
        ws = request.workspace
        return Response({
            "mailboxes": health_summary(ws), "policy": _policy(services.policy(ws)),
            "totals": metrics(ws), "series": daily_series(ws, 30),
            "domains": [{"id": str(d.id), "domain": d.domain, "spf": d.spf_status, "dkim": d.dkim_status,
                         "dmarc": d.dmarc_status, "last_checked_at": d.last_checked_at, "blocklist": d.blocklist,
                         "blocklist_checked_at": d.blocklist_checked_at} for d in domains(ws)]})


class Policy(Base):
    def get(self, request, workspace_id):
        return Response(_policy(services.policy(request.workspace)))

    @extend_schema(request=PolicyIn)
    def patch(self, request, workspace_id):
        s = PolicyIn(data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        return Response(_policy(services.update_policy(request.workspace, request.user, dict(s.validated_data),
                                                       request)))


class MailboxHealth(Base):
    def get(self, request, workspace_id, mailbox_id):
        from apps.mailboxes.services import require
        return Response(services.mailbox_health(request.workspace, require(request.workspace, mailbox_id)))


class DomainHealth(Base):
    def get(self, request, workspace_id, domain_id):
        from apps.mailboxes.services import domains
        row = domains(request.workspace).filter(id=domain_id).first()
        if row is None:
            raise NotFound()
        return Response({"id": str(row.id), "domain": row.domain, "spf_status": row.spf_status,
                         "dkim_status": row.dkim_status, "dmarc_status": row.dmarc_status,
                         "records": row.records, "last_checked_at": row.last_checked_at})


class BlocklistCheck(Base):
    @extend_schema(request=None)
    def post(self, request, workspace_id, domain_id):
        from apps.mailboxes.services import domains
        row = domains(request.workspace).filter(id=domain_id).first()
        if row is None:
            raise NotFound()
        hit("blocklist", str(request.workspace.id), 20, 3600)
        services.check_blocklist(request.workspace, row, request.user, request)
        return Response({"id": str(row.id), "domain": row.domain, "blocklist": row.blocklist,
                         "blocklist_checked_at": row.blocklist_checked_at})


class ThrottleOrPause(Base):
    @extend_schema(request=ActionIn)
    def post(self, request, workspace_id, campaign_id):
        from apps.campaigns import services as campaigns
        s = ActionIn(data=request.data)
        s.is_valid(raise_exception=True)
        action = s.validated_data["action"]
        campaign = campaigns.require(request.workspace, campaign_id)
        if action == "pause":
            campaigns.pause(request.workspace, campaign.id, s.validated_data["reason"], request.user)
        elif action == "resume":
            campaigns.resume(request.workspace, campaign.id, request.user)
        else:
            campaigns.throttle(request.workspace, campaign, request.user)
        campaign.refresh_from_db()
        return Response({"id": str(campaign.id), "status": campaign.status, "pause_reason": campaign.pause_reason})


class PlacementTest(Base):
    """FR-DLV-07: only addresses that belong to the team may be used as seeds."""

    @extend_schema(request=PlacementIn)
    def post(self, request, workspace_id):
        from apps.campaigns.services import send_test
        s = PlacementIn(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        hit("placement", str(request.workspace.id), 5, 3600)
        if not d["seeds"]:
            raise Invalid("Add at least one seed address.")
        return Response({"results": send_test(request.workspace, request.user, mailbox_id=d["mailbox_id"],
                                              recipients=d["seeds"], subject=d["subject"], body=d["body"])})
