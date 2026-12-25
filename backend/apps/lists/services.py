"""Static and saved dynamic lead lists (FR-DAT-06, FR-CMP-08)."""
from django.db import IntegrityError, transaction
from django.db.models import Count

from apps.companies.services import valid_uuid
from apps.leads import services as leads
from shared.errors import Conflict, Invalid, NotFound, RuleFailed

from .models import LeadList, LeadListItem

FILTER_KEYS = {"status", "min_score", "max_score", "industry", "geography", "employee_min", "employee_max",
               "tags", "source", "email_status", "company_id", "owner_id", "icp_version_id", "q"}


def get(ws, id):
    pk = valid_uuid(id)
    return LeadList.objects.filter(workspace_id=ws.id, id=pk).first() if pk else None


def require(ws, id):
    lead_list = get(ws, id)
    if lead_list is None:
        raise NotFound("That list was not found.")
    return lead_list


def validate_filter(ws, definition):
    if not isinstance(definition, dict):
        raise Invalid("The filter must be an object.", fields={"filter_definition": ["Invalid."]})
    unknown = set(definition) - FILTER_KEYS
    if unknown:
        raise Invalid(f"Unknown filter: {', '.join(sorted(unknown))}.",
                      fields={"filter_definition": ["Unknown filter."]})
    leads.filter_queryset(ws, definition)  # rejects non-numeric bounds now rather than later
    return definition


def queryset(ws, lead_list):
    """Leads in a list; dynamic lists are evaluated on read."""
    if lead_list.list_type == "dynamic":
        return leads.filter_queryset(ws, lead_list.filter_definition)
    members = LeadListItem.objects.filter(workspace_id=ws.id, lead_list=lead_list).values("lead_id")
    return leads.filter_queryset(ws, {}).filter(id__in=members)


def lead_ids(ws, lead_list) -> list:
    return list(queryset(ws, lead_list).order_by("-score", "id").values_list("id", flat=True))


def all_with_counts(ws, q=None):
    qs = LeadList.objects.filter(workspace_id=ws.id).annotate(static_count=Count("items")).order_by("name")
    return qs.filter(name__icontains=q) if q else qs


def count(ws, lead_list):
    return queryset(ws, lead_list).count()


def create(ws, *, name, list_type="static", filter_definition=None, actor=None):
    definition = validate_filter(ws, filter_definition or {}) if list_type == "dynamic" else {}
    if LeadList.objects.filter(workspace_id=ws.id, name=name).exists():
        raise Conflict("A list with that name already exists.")
    try:
        with transaction.atomic():
            return LeadList.objects.create(workspace=ws, name=name, list_type=list_type,
                                           filter_definition=definition, created_by=actor)
    except IntegrityError:
        raise Conflict("A list with that name already exists.")


def get_or_create_static(ws, name, actor=None):
    existing = LeadList.objects.filter(workspace_id=ws.id, name=name).first()
    if existing:
        _must_be_static(existing)
        return existing
    return create(ws, name=name, actor=actor)


def _must_be_static(lead_list):
    if lead_list.list_type != "static":
        raise RuleFailed("Dynamic lists are defined by their filter; members cannot be edited by hand.")


def add_leads(ws, lead_list, ids):
    _must_be_static(lead_list)
    found = [r.id for r in leads.get_many(ws, ids)]
    have = set(LeadListItem.objects.filter(lead_list=lead_list, lead_id__in=found).values_list("lead_id", flat=True))
    LeadListItem.objects.bulk_create(
        [LeadListItem(workspace=ws, lead_list=lead_list, lead_id=i) for i in found if i not in have],
        ignore_conflicts=True, batch_size=1000)
    return len(set(found) - have)


def remove_leads(ws, lead_list, ids):
    _must_be_static(lead_list)
    pks = [p for p in map(valid_uuid, ids) if p]
    return LeadListItem.objects.filter(workspace_id=ws.id, lead_list=lead_list, lead_id__in=pks).delete()[0]


def transfer_memberships(ws, from_lead_id, to_lead_id):
    have = LeadListItem.objects.filter(workspace_id=ws.id, lead_id=to_lead_id).values("lead_list_id")
    LeadListItem.objects.filter(workspace_id=ws.id, lead_id=from_lead_id).exclude(
        lead_list_id__in=have).update(lead_id=to_lead_id)


def flag_purchased(ws, lead_list):
    lead_list.flagged_purchased = True
    lead_list.save(update_fields=["flagged_purchased"])


def export_tables(ws):
    """This module's part of the workspace data export (no secrets)."""
    from shared.export import rows

    from . import models as m
    return {
        "lists": rows(m.LeadList, ws, "name list_type filter_definition flagged_purchased created_by"),
        "list_members": rows(m.LeadListItem, ws, "lead_list lead"),
    }
