"""Suppression list, privacy requests, abuse flags, domain blocks and one-click unsubscribe
(FR-CMP-01..11)."""
import csv
import io

from django.conf import settings
from django.core import signing
from django.core.validators import validate_email
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import HttpResponse
from django.utils.html import escape
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.renderers import BaseRenderer
from rest_framework.response import Response
from rest_framework.views import APIView

from shared.api import WorkspaceAPIView, page
from shared.csvsafe import cell
from shared.db import workspace_context
from shared.errors import Forbidden, Invalid, NotFound
from shared.renderers import EnvelopeRenderer
from shared.ratelimit import client_ip, hit

from . import privacy, services
from .models import AbuseFlag, DataSubjectRequest, GlobalDomainBlock, SuppressionEntry


class SuppressionRow(serializers.ModelSerializer):
    class Meta:
        model = SuppressionEntry
        fields = ["id", "email", "reason", "source", "created_at"]


class SuppressIn(serializers.Serializer):
    email = serializers.EmailField()


class PrivacyIn(serializers.Serializer):
    email = serializers.EmailField()
    kind = serializers.ChoiceField(["export", "delete"])
    confirm = serializers.BooleanField(default=False)


class PrivacyRow(serializers.ModelSerializer):
    class Meta:
        model = DataSubjectRequest
        fields = ["id", "contact_email", "kind", "status", "created_at", "completed_at"]


class FlagRow(serializers.ModelSerializer):
    class Meta:
        model = AbuseFlag
        fields = ["id", "kind", "detail", "status", "created_at"]


class BlockIn(serializers.Serializer):
    domain = serializers.RegexField(r"^(?=.{4,253}$)([A-Za-z0-9-]{1,63}\.)+[A-Za-z]{2,63}$")
    reason = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")


def _valid(cls, request):
    s = cls(data=request.data)
    s.is_valid(raise_exception=True)
    return s.validated_data


class Base(WorkspaceAPIView):
    read_permission, write_permission = "compliance.read", "compliance.manage"


def _entries(request):
    qs = SuppressionEntry.objects.filter(workspace_id=request.workspace.id).order_by("-created_at")
    if request.query_params.get("q"):
        qs = qs.filter(email__icontains=request.query_params["q"].lower())
    if request.query_params.get("reason"):
        qs = qs.filter(reason=request.query_params["reason"])
    return qs


class Suppressions(Base):
    def get(self, request, workspace_id):
        return page(self, _entries(request), SuppressionRow)

    @extend_schema(request=SuppressIn)
    def post(self, request, workspace_id):
        d = _valid(SuppressIn, request)
        entry = services.suppress(request.workspace, d["email"], "manual", "manual", request.user, request)
        return Response(SuppressionRow(entry).data, status=201)


class SuppressionDetail(Base):
    def delete(self, request, workspace_id, entry_id):
        entry = SuppressionEntry.objects.filter(workspace_id=request.workspace.id, id=entry_id).first()
        if entry is None:
            raise NotFound()
        services.unsuppress(request.workspace, entry, request.user, request)
        return Response(status=204)


class SuppressionImport(Base):
    parser_classes = [MultiPartParser]

    def post(self, request, workspace_id):
        upload = request.FILES.get("file")
        if upload is None:
            raise Invalid("Attach a CSV file.")
        if upload.size > settings.MAX_IMPORT_BYTES:
            raise Invalid("The file is too large (5 MB maximum).")
        hit("suppression-import", str(request.workspace.id), 10, 3600)
        try:
            text = upload.read().decode("utf-8-sig")
        except UnicodeDecodeError:
            raise Invalid("Save the file as UTF-8 CSV.")
        try:
            rows = list(csv.reader(io.StringIO(text)))
        except csv.Error:
            raise Invalid("That file is not valid CSV.")
        if len(rows) > settings.MAX_IMPORT_ROWS + 1:
            raise Invalid(f"Import at most {settings.MAX_IMPORT_ROWS:,} rows at a time.")
        column = 0
        if rows:
            header = [c.strip().lower() for c in rows[0]]
            if "email" in header:
                column, rows = header.index("email"), rows[1:]
        added, skipped, invalid = 0, 0, 0
        existing = set(SuppressionEntry.objects.filter(workspace_id=request.workspace.id)
                       .values_list("email", flat=True))
        for row in rows:
            email = services.normalize(row[column] if len(row) > column else "")
            try:
                validate_email(email)
            except ValidationError:
                invalid += 1
                continue
            if email in existing:
                skipped += 1
                continue
            services.suppress(request.workspace, email, "import", "csv", request.user)
            existing.add(email)
            added += 1
        return Response({"added": added, "already_suppressed": skipped, "invalid": invalid}, status=201)


class SuppressionExport(Base):
    def get(self, request, workspace_id):
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="suppressions.csv"'
        out = csv.writer(response)
        out.writerow(["email", "reason", "source", "created_at"])
        for e in _entries(request).iterator():
            out.writerow([cell(e.email), e.reason, cell(e.source), e.created_at.isoformat()])
        return response


class ContactUnsubscribe(Base):
    def post(self, request, workspace_id, contact_id):
        from apps.campaigns.services import stop_for_contact
        from apps.channels.services import require_contact, set_consent
        contact = require_contact(request.workspace, contact_id)
        if not contact.email:
            raise Invalid("This contact has no email address.")
        with transaction.atomic():
            services.suppress(request.workspace, contact.email, "unsubscribe", "team_member", request.user, request)
            set_consent(request.workspace, contact, "email", "revoked", "Unsubscribed by a team member", request.user)
            stop_for_contact(request.workspace, contact.id, "unsubscribed")
        return Response({"unsubscribed": True})


class PrivacyRequests(Base):
    read_permission = "compliance.manage"

    def get(self, request, workspace_id):
        return page(self, DataSubjectRequest.objects.filter(workspace_id=request.workspace.id)
                    .order_by("-created_at"), PrivacyRow)

    @extend_schema(request=PrivacyIn)
    def post(self, request, workspace_id):
        d = _valid(PrivacyIn, request)
        if d["kind"] == "delete" and not d["confirm"]:
            raise Invalid("Confirm that this person's data should be permanently deleted.")
        row = privacy.process(request.workspace, d["email"], d["kind"], request.user)
        return Response({**PrivacyRow(row).data, "result": row.result}, status=201)


class PrivacyRequestDetail(Base):
    read_permission = "compliance.manage"

    def get(self, request, workspace_id, request_id):
        row = DataSubjectRequest.objects.filter(workspace_id=request.workspace.id, id=request_id).first()
        if row is None:
            raise NotFound()
        return Response({**PrivacyRow(row).data, "result": row.result})


class AbuseFlags(Base):
    def get(self, request, workspace_id):
        return page(self, AbuseFlag.objects.filter(workspace_id=request.workspace.id).order_by("-created_at"),
                    FlagRow)


class DomainBlocks(APIView):
    """FR-CMP-11: platform staff only."""
    permission_classes = [IsAuthenticated]

    def check_permissions(self, request):
        from apps.platform_admin.services import is_staff
        super().check_permissions(request)
        if not is_staff(request.user):
            raise Forbidden()

    def get(self, request):
        return Response([{"id": str(b.id), "domain": b.domain, "reason": b.reason, "created_at": b.created_at}
                         for b in GlobalDomainBlock.objects.order_by("domain")[:1000]])

    @extend_schema(request=BlockIn)
    def post(self, request):
        from apps.audit.services import record
        d = _valid(BlockIn, request)
        block, _ = GlobalDomainBlock.objects.update_or_create(domain=d["domain"].lower(),
                                                              defaults={"reason": d["reason"]})
        record(None, request.user, "platform.domain_blocked", block, {"domain": block.domain}, actor_type="staff")
        return Response({"id": str(block.id), "domain": block.domain}, status=201)


class DomainBlockDetail(DomainBlocks):
    http_method_names = ["delete", "options"]

    def delete(self, request, block_id):
        from apps.audit.services import record
        block = GlobalDomainBlock.objects.filter(id=block_id).first()
        if block is None:
            raise NotFound()
        record(None, request.user, "platform.domain_unblocked", block, {"domain": block.domain}, actor_type="staff")
        block.delete()
        return Response(status=204)


class GlobalSuppressions(DomainBlocks):
    """Platform-wide address suppression. Staff may read; only platform administrators may change it."""

    def check_permissions(self, request):
        from apps.platform_admin.services import is_admin
        super().check_permissions(request)
        if request.method not in ("GET", "HEAD", "OPTIONS") and not is_admin(request.user):
            raise Forbidden("This action needs a platform administrator.")

    def get(self, request):
        qs = services.global_entries()
        if request.query_params.get("q"):
            qs = qs.filter(email__icontains=request.query_params["q"].lower())
        return page(self, qs, SuppressionRow)

    @extend_schema(request=SuppressIn)
    def post(self, request):
        d = _valid(SuppressIn, request)
        return Response(SuppressionRow(services.add_global(d["email"], request.user, request)).data, status=201)


class GlobalSuppressionDetail(GlobalSuppressions):
    http_method_names = ["delete", "options"]

    def delete(self, request, entry_id):
        services.remove_global(entry_id, request.user, request)
        return Response(status=204)


def _page(title, body):
    return HttpResponse(f"<!doctype html><html lang='en'><head><meta charset='utf-8'>"
                        f"<meta name='viewport' content='width=device-width, initial-scale=1'>"
                        f"<title>{title}</title></head><body><main><h1>{title}</h1>{body}</main></body></html>")


class _HTMLRenderer(BaseRenderer):
    """Lets browsers negotiate text/html; success pages are plain HttpResponses, errors render here."""
    media_type, format = "text/html", "html"

    def render(self, data, accepted_media_type=None, renderer_context=None):
        return f"<!doctype html><title>Unsubscribe</title><p>{escape((data or {}).get('message', ''))}</p>"


class Unsubscribe(APIView):
    """RFC 8058 one-click target and the visible link. No login, no CSRF: the signed token is the authority.
    GET never changes state, so link scanners cannot unsubscribe people by accident."""
    authentication_classes = []
    permission_classes = [AllowAny]
    parser_classes = [FormParser, MultiPartParser, JSONParser]
    renderer_classes = [EnvelopeRenderer, _HTMLRenderer]

    def _read(self, request, token):
        hit("unsubscribe", client_ip(request), 600, 60)
        try:
            return services.read_unsubscribe_token(token)
        except signing.BadSignature:
            raise NotFound("This unsubscribe link is not valid.")

    def get(self, request, token):
        ws_id, email = self._read(request, token)
        with workspace_context(ws_id):
            from apps.tenancy.services import get_workspace
            ws = get_workspace(ws_id)
            done = ws is not None and services.is_suppressed(ws.id, email)
        name = (ws.sender_identity or ws.name) if ws else "this sender"
        if "text/html" not in request.headers.get("Accept", ""):
            return Response({"email": email, "sender": name, "unsubscribed": done})
        if done:
            return _page("You are unsubscribed", f"<p>{escape(email)} will not receive more email.</p>")
        return _page("Unsubscribe", f"<p>Stop email from {escape(name)} to {escape(email)}?</p>"
                                    "<form method='post'><button type='submit'>Unsubscribe</button></form>")

    def post(self, request, token):
        ws_id, email = self._read(request, token)
        with workspace_context(ws_id):
            from apps.sending import services as sending
            from apps.tenancy.services import get_workspace
            ws = get_workspace(ws_id)
            if ws is None:
                raise NotFound()
            unsubscribe(ws, email, sending)
        if "text/html" in request.headers.get("Accept", ""):
            return _page("You are unsubscribed", f"<p>{escape(email)} will not receive more email.</p>")
        return Response({"email": email, "unsubscribed": True})


def unsubscribe(ws, email, sending):
    """Immediate across every campaign (FR-CMP-03)."""
    from apps.campaigns.services import stop_for_contact
    from apps.contacts.services import get_by_email
    services.suppress(ws, email, "unsubscribe", "one_click")
    job = sending.latest_to(ws, email)
    if job is not None:
        sending.record_event(ws, job, "unsubscribe")
    sending.cancel_pending(ws, email=email, reason="suppressed_unsubscribe", keep_replies=False)
    contact = get_by_email(ws, email)
    if contact is not None:
        stop_for_contact(ws, contact.id, "unsubscribed")
