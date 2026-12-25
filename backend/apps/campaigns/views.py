"""Campaign, sequence, template and copywriter endpoints (FR-SEQ-01..11)."""
from drf_spectacular.utils import extend_schema
from rest_framework.response import Response

from shared.api import WorkspaceAPIView, WorkspaceViewSet, page
from shared.errors import Invalid, NotFound
from shared.ratelimit import hit

from . import copywriter, serializers as s, services
from .models import Campaign, MessageTemplate


def _valid(cls, request, **kw):
    serializer = cls(data=request.data, **kw)
    serializer.is_valid(raise_exception=True)
    return serializer.validated_data


def _detail(request, campaign, status=200):
    return Response(s.CampaignSerializer(campaign, context={"request": request, "detail": True}).data, status=status)


def _contact(ws, data):
    """Resolve an optional contact from contact_id or lead_id inside this workspace."""
    from apps.contacts.services import get as get_contact
    from apps.leads.services import get as get_lead
    contact_id = data.get("contact_id")
    if not contact_id and data.get("lead_id"):
        lead = get_lead(ws, data["lead_id"])
        if lead is None:
            raise NotFound()
        contact_id = lead.contact_id
    if not contact_id:
        return None
    contact = get_contact(ws, contact_id)
    if contact is None:
        raise NotFound()
    return contact


class Campaigns(WorkspaceAPIView):
    read_permission, write_permission = "campaigns.read", "campaigns.write"

    def get(self, request, workspace_id):
        qs = services.queryset(request.workspace).select_related("audience_list")
        p = request.query_params
        if p.get("status"):
            qs = qs.filter(status=p["status"])
        if p.get("q"):
            qs = qs.filter(name__icontains=p["q"])
        if p.get("ordering") in ("name", "-name", "created_at", "-created_at", "status"):
            qs = qs.order_by(p["ordering"])
        return page(self, qs, s.CampaignSerializer)

    @extend_schema(request=s.CampaignSerializer)
    def post(self, request, workspace_id):
        d = _valid(s.CampaignSerializer, request, context={"request": request})
        return _detail(request, services.create(request.workspace, request.user, d), 201)


class CampaignSummaries(WorkspaceAPIView):
    read_permission = "campaigns.read"

    def get(self, request, workspace_id):
        return Response(services.list_summaries(request.workspace))


class CampaignDetail(WorkspaceAPIView):
    read_permission, write_permission = "campaigns.read", "campaigns.write"

    def get(self, request, workspace_id, campaign_id):
        return _detail(request, services.require(request.workspace, campaign_id))

    @extend_schema(request=s.CampaignSerializer)
    def patch(self, request, workspace_id, campaign_id):
        campaign = services.require(request.workspace, campaign_id)
        d = _valid(s.CampaignSerializer, request, context={"request": request}, partial=True)
        return _detail(request, services.update(request.workspace, campaign, request.user, d))

    def delete(self, request, workspace_id, campaign_id):
        services.delete(request.workspace, services.require(request.workspace, campaign_id), request.user)
        return Response(status=204)


class CampaignValidate(WorkspaceAPIView):
    write_permission = "campaigns.write"

    def post(self, request, workspace_id, campaign_id):
        return Response(services.validate(request.workspace, services.require(request.workspace, campaign_id)))


class CampaignDryRun(WorkspaceAPIView):
    write_permission = "campaigns.write"

    def post(self, request, workspace_id, campaign_id):
        return Response(services.dry_run(request.workspace, services.require(request.workspace, campaign_id)))


class CampaignSchedule(WorkspaceAPIView):
    write_permission = "campaigns.send"

    @extend_schema(request=s.ScheduleIn)
    def post(self, request, workspace_id, campaign_id):
        d = _valid(s.ScheduleIn, request)
        campaign = services.require(request.workspace, campaign_id)
        if d["dry_run"]:
            return Response(services.dry_run(request.workspace, campaign))
        result = services.schedule(request.workspace, campaign, request.user,
                                   mailbox_ids=d.get("mailbox_ids"), start_at=d.get("start_at"))
        return Response(result, status=202)


class CampaignAction(WorkspaceAPIView):
    write_permission = "campaigns.send"

    def post(self, request, workspace_id, campaign_id, action):
        ws = request.workspace
        campaign = services.require(ws, campaign_id)
        if action == "pause":
            services.pause(ws, campaign.id, str(request.data.get("reason") or "Paused by a team member."),
                           request.user)
        elif action == "resume":
            services.resume(ws, campaign.id, request.user)
        elif action == "archive":
            services.archive(ws, campaign, request.user)
        else:
            raise Invalid("Unknown action.")
        campaign.refresh_from_db()
        return _detail(request, campaign)


class CampaignEnrollments(WorkspaceAPIView):
    read_permission = "campaigns.read"

    def get(self, request, workspace_id, campaign_id):
        qs = services.enrollments(request.workspace, services.require(request.workspace, campaign_id))
        if request.query_params.get("status"):
            qs = qs.filter(status=request.query_params["status"])
        return page(self, qs, s.EnrollmentRow)


class CampaignStats(WorkspaceAPIView):
    read_permission = "campaigns.read"

    def get(self, request, workspace_id, campaign_id):
        from apps.sending.services import metrics
        campaign = services.require(request.workspace, campaign_id)
        return Response({"metrics": metrics(request.workspace, campaign_id=campaign.id),
                         "enrollments": services.enrollment_counts(request.workspace, campaign)})


class TestSend(WorkspaceAPIView):
    write_permission = "campaigns.send"

    @extend_schema(request=s.TestSendIn)
    def post(self, request, workspace_id):
        d = _valid(s.TestSendIn, request)
        hit("test-send", str(request.workspace.id), 20, 3600)
        return Response({"results": services.send_test(
            request.workspace, request.user, mailbox_id=d["mailbox_id"], recipients=d["recipients"],
            subject=d["subject"], body=d["body"], contact=_contact(request.workspace, d))})


class Templates(WorkspaceViewSet):
    queryset = MessageTemplate.objects.all().order_by("-updated_at")
    serializer_class = s.TemplateSerializer
    read_permission, write_permission = "campaigns.read", "campaigns.write"
    audit_name = "template"

    def get_queryset(self):
        qs = super().get_queryset()
        if getattr(self, "swagger_fake_view", False):
            return qs
        p = self.request.query_params
        if p.get("q"):
            qs = qs.filter(name__icontains=p["q"])
        if p.get("variant"):
            qs = qs.filter(variant=p["variant"])
        return qs


class TemplatePreview(WorkspaceAPIView):
    action_permissions = {"POST": "campaigns.read"}

    @extend_schema(request=s.PreviewIn)
    def post(self, request, workspace_id):
        d = _valid(s.PreviewIn, request)
        contact = _contact(request.workspace, d)
        return Response(services.preview(request.workspace, subject=d["subject"], body=d["body"], contact=contact,
                                         seed=str(d.get("lead_id") or d.get("contact_id") or "preview")))


class CopywriterDraft(WorkspaceAPIView):
    write_permission = "campaigns.write"

    @extend_schema(request=s.DraftIn)
    def post(self, request, workspace_id):
        d = _valid(s.DraftIn, request)
        hit("copywriter", str(request.workspace.id), 120, 3600)
        contact = _contact(request.workspace, d)
        if contact is None:
            raise Invalid("Choose a contact or lead to write for.")
        result = copywriter.draft(request.workspace, contact, goal=d["goal"], offer=d["offer"], variant=d["variant"])
        if d["save_as"]:
            template = MessageTemplate.objects.create(
                workspace_id=request.workspace.id, name=d["save_as"], subject=result["template_subject"],
                body=result["template_body"], variant=result["variant"], claims=result["claims"],
                spam_score=result["spam_score"])
            result["template_id"] = str(template.id)
        return Response(result)
