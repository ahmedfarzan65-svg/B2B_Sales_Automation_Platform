"""Lead list endpoints (FR-DAT-06, FR-DAT-08, FR-DAT-09)."""
from django.db import transaction
from django.http import HttpResponse
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.response import Response

from apps.audit.services import record
from apps.leads import services as leads
from apps.leads.serializers import BulkIn, LeadOut
from shared.api import WorkspaceAPIView, page
from shared.errors import Conflict, Forbidden

from . import services
from .models import LeadList


class ListOut(serializers.ModelSerializer):
    lead_count = serializers.SerializerMethodField()

    class Meta:
        model = LeadList
        fields = ["id", "name", "list_type", "filter_definition", "flagged_purchased", "lead_count", "created_at"]

    def get_lead_count(self, obj):
        if obj.list_type == "static" and hasattr(obj, "static_count"):
            return obj.static_count
        return services.count(self.context["request"].workspace, obj)


class ListIn(serializers.Serializer):
    name = serializers.CharField(max_length=120)
    list_type = serializers.ChoiceField(["static", "dynamic"], default="static")
    filter_definition = serializers.DictField(required=False)
    lead_ids = serializers.ListField(child=serializers.UUIDField(), required=False, max_length=5000)
    flagged_purchased = serializers.BooleanField(required=False)


class ItemsIn(serializers.Serializer):
    lead_ids = serializers.ListField(child=serializers.UUIDField(), min_length=1, max_length=5000)


class ListBulkIn(BulkIn):
    ids = serializers.ListField(child=serializers.UUIDField(), required=False, max_length=1000)


def _data(cls, request, **kw):
    s = cls(data=request.data, **kw)
    s.is_valid(raise_exception=True)
    return s.validated_data


class _Base(WorkspaceAPIView):
    read_permission, write_permission = "lists.read", "lists.write"

    def out(self, obj):
        return ListOut(obj, context={"request": self.request}).data


class Lists(_Base):
    def get(self, request, workspace_id):
        return page(self, services.all_with_counts(request.workspace, request.query_params.get("q")), ListOut)

    @extend_schema(request=ListIn, responses=ListOut)
    def post(self, request, workspace_id):
        d = _data(ListIn, request)
        with transaction.atomic():
            obj = services.create(request.workspace, name=d["name"], list_type=d["list_type"],
                                  filter_definition=d.get("filter_definition"), actor=request.user)
            if d.get("flagged_purchased"):
                services.flag_purchased(request.workspace, obj)
            if d.get("lead_ids"):
                services.add_leads(request.workspace, obj, d["lead_ids"])
            record(request.workspace, request.user, "list.created", obj, request=request)
        return Response(self.out(obj), status=201)


class ListDetail(_Base):
    def get(self, request, workspace_id, list_id):
        return Response(self.out(services.require(request.workspace, list_id)))

    @extend_schema(request=ListIn, responses=ListOut)
    def patch(self, request, workspace_id, list_id):
        ws = request.workspace
        obj = services.require(ws, list_id)
        d = _data(ListIn, request, partial=True)
        with transaction.atomic():
            if d.get("name") and d["name"] != obj.name:
                if LeadList.objects.filter(workspace=ws, name=d["name"]).exists():
                    raise Conflict("A list with that name already exists.")
                obj.name = d["name"]
            if "filter_definition" in d and obj.list_type == "dynamic":
                obj.filter_definition = services.validate_filter(ws, d["filter_definition"])
            if "flagged_purchased" in d:
                obj.flagged_purchased = d["flagged_purchased"]
            obj.save()
            record(ws, request.user, "list.updated", obj, {"fields": sorted(d)}, request)
        return Response(self.out(obj))

    def delete(self, request, workspace_id, list_id):
        obj = services.require(request.workspace, list_id)
        with transaction.atomic():
            record(request.workspace, request.user, "list.deleted", obj, request=request)
            obj.delete()  # ProtectedError (used by a campaign) becomes 409
        return Response(status=204)


class ListLeads(_Base):
    def get(self, request, workspace_id, list_id):
        obj = services.require(request.workspace, list_id)
        ordering = leads.ORDERING.get(request.query_params.get("ordering"), "-score")
        qs = services.queryset(request.workspace, obj).order_by(ordering, "id")
        if q := request.query_params.get("q"):
            qs = qs.filter(id__in=leads.filter_queryset(request.workspace, {"q": q}).values("id"))
        return page(self, qs, LeadOut)


class ListItems(_Base):
    @extend_schema(request=ItemsIn)
    def post(self, request, workspace_id, list_id):
        obj = services.require(request.workspace, list_id)
        ids = _data(ItemsIn, request)["lead_ids"]
        with transaction.atomic():
            added = services.add_leads(request.workspace, obj, ids)
            record(request.workspace, request.user, "list.leads_added", obj, {"count": added}, request)
        return Response({"added": added})

    @extend_schema(request=ItemsIn)
    def delete(self, request, workspace_id, list_id):
        obj = services.require(request.workspace, list_id)
        ids = _data(ItemsIn, request)["lead_ids"]
        with transaction.atomic():
            removed = services.remove_leads(request.workspace, obj, ids)
            record(request.workspace, request.user, "list.leads_removed", obj, {"count": removed}, request)
        return Response({"removed": removed})


class ListBulkActions(_Base):
    """Apply a lead bulk action to the selected ids, or to every lead in the list."""
    write_permission = "leads.write"

    @extend_schema(request=ListBulkIn)
    def post(self, request, workspace_id, list_id):
        ws = request.workspace
        obj = services.require(ws, list_id)
        d = dict(_data(ListBulkIn, request))
        action = d.pop("action")
        if action == "delete" and not request.membership.can("leads.delete"):
            raise Forbidden("Only an admin can delete leads.")
        members = services.lead_ids(ws, obj)
        chosen = d.pop("ids", None)
        ids = [i for i in chosen if i in set(members)] if chosen else members
        if action in ("remove_from_list", "move_to_list"):
            d.setdefault("from_list_id", obj.id)
            if action == "remove_from_list":
                d["list_id"] = obj.id
        return Response(leads.bulk(ws, request.user, ids, action, **d))


class ListExport(WorkspaceAPIView):
    read_permission = "analytics.export"

    def get(self, request, workspace_id, list_id):
        obj = services.require(request.workspace, list_id)
        body = leads.export_csv(request.workspace, services.queryset(request.workspace, obj).order_by("-score", "id"))
        response = HttpResponse(body, content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = 'attachment; filename="list.csv"'
        record(request.workspace, request.user, "list.exported", obj, request=request)
        return response
