"""LeadService (FR-DAT-01, FR-DAT-07, FR-DAT-08, FR-DAT-09, FR-CRM-08 lead score)."""
import csv
import io
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.utils import timezone

from apps.companies import services as companies
from apps.contacts import services as contacts
from shared import cache, outbox
from shared.csvsafe import cell
from shared.errors import Invalid, NotFound, RuleFailed

from .importing import erase_rows as erase_import_rows  # noqa: F401  (service surface)
from .importing import import_companies  # noqa: F401
from .models import LEAD_STATUSES, Lead

FIT_WEIGHT, ENGAGEMENT_WEIGHT = Decimal("0.7"), Decimal("0.3")
ORDERING = {"score": "score", "-score": "-score", "fit_score": "fit_score", "-fit_score": "-fit_score",
            "created_at": "created_at", "-created_at": "-created_at", "updated_at": "updated_at",
            "-updated_at": "-updated_at", "status": "status", "-status": "-status",
            "company": "company__name", "-company": "-company__name"}


def combine_score(fit, engagement):
    """Lead score = 70% ICP fit + 30% engagement. The baselines are either component alone."""
    return (Decimal(str(fit)) * FIT_WEIGHT + Decimal(str(engagement)) * ENGAGEMENT_WEIGHT).quantize(Decimal("0.01"))


def invalidate(ws):
    cache.invalidate(ws.id, "leads")


def _base(ws):
    return Lead.objects.filter(workspace_id=ws.id).select_related("contact", "contact__company", "company", "owner")


def get(ws, id):
    pk = companies.valid_uuid(id)
    return _base(ws).filter(id=pk).first() if pk else None


def require(ws, id):
    lead = get(ws, id)
    if lead is None:
        raise NotFound()
    return lead


def get_many(ws, ids):
    pks = [p for p in map(companies.valid_uuid, ids) if p]
    return list(_base(ws).filter(id__in=pks))


def for_contact(ws, contact_id):
    pk = companies.valid_uuid(contact_id)
    return _base(ws).filter(contact_id=pk).first() if pk else None


def _list_values(value):
    if value in (None, ""):
        return []
    items = value if isinstance(value, (list, tuple)) else str(value).split(",")
    return [str(v).strip() for v in items if str(v).strip()]


def _number(value, name):
    try:
        number = Decimal(str(value))
    except ArithmeticError:
        number = None
    if number is None or not number.is_finite():
        raise Invalid(f"{name} must be a number.")
    return number


def filter_queryset(ws, filters: dict):
    """Shared by the lead grid and dynamic lists."""
    f = filters or {}
    qs = _base(ws)
    if statuses := _list_values(f.get("status")):
        qs = qs.filter(status__in=statuses)
    if f.get("min_score") not in (None, ""):
        qs = qs.filter(score__gte=_number(f["min_score"], "min_score"))
    if f.get("max_score") not in (None, ""):
        qs = qs.filter(score__lte=_number(f["max_score"], "max_score"))
    for key, path in (("industry", "company__industry"), ("geography", "company__geography")):
        if values := _list_values(f.get(key)):
            cond = Q()
            for value in values:
                cond |= Q(**{f"{path}__icontains": value})
            qs = qs.filter(cond)
    if f.get("employee_min") not in (None, ""):
        qs = qs.filter(company__employee_count__gte=_number(f["employee_min"], "employee_min"))
    if f.get("employee_max") not in (None, ""):
        qs = qs.filter(company__employee_count__lte=_number(f["employee_max"], "employee_max"))
    if tags := _list_values(f.get("tags") or f.get("tag")):
        cond = Q()
        for tag in tags:
            cond |= Q(tags__contains=[tag])
        qs = qs.filter(cond)
    if sources := _list_values(f.get("source")):
        qs = qs.filter(source__in=sources)
    if email_status := _list_values(f.get("email_status")):
        qs = qs.filter(contact__email_status__in=email_status)
    for key in ("company_id", "owner_id", "icp_version_id"):
        if f.get(key) or (key == "icp_version_id" and f.get("icp_version")):
            pk = companies.valid_uuid(f.get(key) or f.get("icp_version"))
            qs = qs.filter(**{key: pk}) if pk else qs.none()
    if q := str(f.get("q") or "").strip():
        qs = qs.filter(Q(contact__first_name__icontains=q) | Q(contact__last_name__icontains=q)
                       | Q(contact__email__icontains=q) | Q(company__name__icontains=q)
                       | Q(contact__job_title__icontains=q))
    return qs


def search(ws, filters):
    ordering = ORDERING.get((filters or {}).get("ordering"), "-score")
    return filter_queryset(ws, filters).order_by(ordering, "-created_at", "id")


@transaction.atomic
def create(ws, *, contact=None, company=None, icp_version=None, source="manual", actor=None):
    """One lead per contact (or per company when there is no contact). Returns (lead, created)."""
    from apps.audit.services import record
    from apps.compliance.services import is_suppressed
    from apps.icp.services import fit_scores_for
    if contact is None and company is None:
        raise Invalid("A lead needs a contact or a company.")
    for obj in (contact, company, icp_version):
        if obj is not None and obj.workspace_id != ws.id:
            raise NotFound()
    company = company or (contact.company if contact else None)
    lookup = {"contact": contact} if contact else {"contact": None, "company": company}
    existing = Lead.objects.filter(workspace_id=ws.id, **lookup).first()
    if existing:
        return existing, False
    version_id = icp_version.id if icp_version else None
    fit = fit_scores_for(ws, version_id, [company] if company else []).get(company.id if company else None, 0)
    status = "suppressed" if contact and contact.email and is_suppressed(ws.id, contact.email) else "new"
    try:
        with transaction.atomic():
            lead = Lead.objects.create(
                workspace=ws, contact=contact, company=company, icp_version=icp_version, source=source[:30],
                status=status, fit_score=fit, score=combine_score(fit, 0),
                owner=actor if getattr(actor, "is_authenticated", False) else None)
    except IntegrityError:
        return Lead.objects.get(workspace_id=ws.id, **lookup), False
    outbox.emit(ws.id, "lead.created", lead, {"lead_id": str(lead.id)})
    record(ws, actor, "lead.created", lead, {"source": source})
    invalidate(ws)
    return lead, True


@transaction.atomic
def set_status(ws, lead_id, status, actor=None):
    """FR-DAT-07. Accepts a lead or an id. Suppressed contacts cannot be moved back."""
    from apps.audit.services import record
    from apps.compliance.services import is_suppressed
    lead = lead_id if isinstance(lead_id, Lead) else require(ws, lead_id)
    if lead.workspace_id != ws.id:
        raise NotFound()
    if status not in LEAD_STATUSES:
        raise Invalid("Unknown status.", fields={"status": ["Unknown status."]})
    old = lead.status
    if old == status:
        return lead
    if old == "suppressed" and lead.contact and lead.contact.email and is_suppressed(ws.id, lead.contact.email):
        raise RuleFailed("This contact is on the suppression list.", code="contact_suppressed")
    lead.status = status
    lead.save(update_fields=["status", "updated_at"])
    outbox.emit(ws.id, "lead.status_changed", lead, {"lead_id": str(lead.id), "from": old, "to": status})
    record(ws, actor, "lead.status_changed", lead, {"from": old, "to": status})
    invalidate(ws)
    return lead


@transaction.atomic
def add_engagement(ws, contact_id, points):
    lead = Lead.objects.select_for_update().filter(workspace_id=ws.id, contact_id=contact_id).first()
    if lead is None:
        return None
    lead.engagement_score = min(max(lead.engagement_score + Decimal(str(points)), Decimal(0)), Decimal(100))
    lead.score = combine_score(lead.fit_score, lead.engagement_score)
    lead.save(update_fields=["engagement_score", "score", "updated_at"])
    invalidate(ws)
    return lead


def status_counts(ws) -> dict:
    def load():
        rows = Lead.objects.filter(workspace_id=ws.id).values("status").annotate(n=Count("id"))
        counts = dict.fromkeys(LEAD_STATUSES, 0)
        counts.update({r["status"]: r["n"] for r in rows})
        return counts
    return cache.remember(ws.id, "leads", "status_counts", 30, load)


def set_fit_scores(ws, scores: dict, version_id):
    """scores: {company_id: fit}. Updates every lead of those companies."""
    leads = list(Lead.objects.filter(workspace_id=ws.id, company_id__in=list(scores)))
    for lead in leads:
        lead.fit_score = Decimal(str(scores[lead.company_id])).quantize(Decimal("0.01"))
        lead.icp_version_id = version_id
        lead.score = combine_score(lead.fit_score, lead.engagement_score)
        lead.updated_at = timezone.now()
    Lead.objects.bulk_update(leads, ["fit_score", "icp_version", "score", "updated_at"], batch_size=500)
    invalidate(ws)
    return len(leads)


def delete_company_only_leads(ws, company_id):
    """A lead without a contact cannot outlive its company."""
    Lead.objects.filter(workspace_id=ws.id, company_id=company_id, contact=None).delete()
    invalidate(ws)


def move_company(ws, from_id, to_id):
    # A company-only lead would duplicate the target's: drop it instead of moving.
    if Lead.objects.filter(workspace_id=ws.id, company_id=to_id, contact=None).exists():
        Lead.objects.filter(workspace_id=ws.id, company_id=from_id, contact=None).delete()
    Lead.objects.filter(workspace_id=ws.id, company_id=from_id).update(company_id=to_id)
    invalidate(ws)


def _absorb(primary, dup):
    primary.tags = sorted({*primary.tags, *dup.tags})
    primary.engagement_score = max(primary.engagement_score, dup.engagement_score)
    primary.fit_score = max(primary.fit_score, dup.fit_score)
    primary.score = combine_score(primary.fit_score, primary.engagement_score)
    if "suppressed" in (primary.status, dup.status):
        primary.status = "suppressed"
    elif primary.status == "new":
        primary.status = dup.status


def merge_contact_leads(ws, from_contact_id, to_contact_id):
    """Called before a duplicate contact is removed."""
    from apps.lists.services import transfer_memberships
    dup = Lead.objects.filter(workspace_id=ws.id, contact_id=from_contact_id).first()
    if dup is None:
        return
    primary = Lead.objects.filter(workspace_id=ws.id, contact_id=to_contact_id).first()
    if primary is None:
        dup.contact_id = to_contact_id
        dup.save(update_fields=["contact", "updated_at"])
    else:
        _absorb(primary, dup)
        primary.save()
        transfer_memberships(ws, dup.id, primary.id)
        dup.delete()
    invalidate(ws)


@transaction.atomic
def merge(ws, primary_id, duplicate_ids, actor=None):
    """FR-DAT-04: POST /leads/merge. Merges the underlying contacts too."""
    from apps.audit.services import record
    from apps.lists.services import transfer_memberships
    primary = require(ws, primary_id)
    duplicates = [d for d in get_many(ws, duplicate_ids) if d.id != primary.id]
    if not duplicates:
        raise Invalid("Choose at least one other lead to merge.")
    for dup in duplicates:
        if primary.contact_id and dup.contact_id:
            contacts.merge(ws, primary.contact_id, [dup.contact_id], actor=actor)
        else:
            _absorb(primary, dup)
            if dup.contact_id:
                primary.contact_id = dup.contact_id
            transfer_memberships(ws, dup.id, primary.id)
            dup.delete()
            primary.save()
        primary = require(ws, primary.id)
    record(ws, actor, "lead.merged", primary, {"merged": [str(i) for i in duplicate_ids]})
    invalidate(ws)
    return primary


def export_for_contact(ws, contact_id):
    return [{"id": str(x.id), "status": x.status, "score": float(x.score), "tags": x.tags, "source": x.source,
             "created_at": x.created_at.isoformat()}
            for x in Lead.objects.filter(workspace_id=ws.id, contact_id=contact_id)]


def delete_many(ws, ids, actor=None):
    from apps.audit.services import record
    with transaction.atomic():
        pks = [p for p in map(companies.valid_uuid, ids) if p]
        qs = Lead.objects.filter(workspace_id=ws.id, id__in=pks)
        n = qs.count()
        qs.delete()
        record(ws, actor, "lead.deleted", None, {"count": n, "ids": [str(p) for p in pks[:100]]})
        invalidate(ws)
    return n


BULK_ACTIONS = ("tag", "untag", "status", "delete", "add_to_list", "move_to_list", "remove_from_list", "assign")


@transaction.atomic
def bulk(ws, actor, ids, action, *, tags=(), status=None, list_id=None, from_list_id=None, owner_id=None):
    """FR-DAT-08. The caller has already checked permissions for `action`."""
    from apps.audit.services import record
    from apps.lists import services as lists
    from apps.tenancy.services import require_member
    if action not in BULK_ACTIONS:
        raise Invalid("Unknown bulk action.", fields={"action": ["Unknown."]})
    rows = get_many(ws, ids)
    errors = []
    if action == "delete":
        return {"affected": delete_many(ws, [r.id for r in rows], actor), "errors": []}
    if action in ("tag", "untag"):
        wanted = {str(t).strip()[:40] for t in tags if str(t).strip()}
        if not wanted:
            raise Invalid("Give at least one tag.", fields={"tags": ["Required."]})
        for lead in rows:
            lead.tags = sorted(set(lead.tags) | wanted if action == "tag" else set(lead.tags) - wanted)
            lead.updated_at = timezone.now()
        Lead.objects.bulk_update(rows, ["tags", "updated_at"], batch_size=500)
    elif action == "status":
        done = []
        for lead in rows:
            try:
                set_status(ws, lead, status, actor=actor)
                done.append(lead)
            except RuleFailed as exc:
                errors.append({"lead_id": str(lead.id), "reason": str(exc.detail)})
        rows = done
    elif action == "assign":
        if owner_id:
            require_member(ws, owner_id)
        Lead.objects.filter(id__in=[r.id for r in rows]).update(owner_id=owner_id, updated_at=timezone.now())
    else:
        if not list_id:
            raise Invalid("Choose a list.", fields={"list_id": ["Required."]})
        target = lists.require(ws, list_id)
        lead_ids = [r.id for r in rows]
        if action == "remove_from_list":
            lists.remove_leads(ws, target, lead_ids)
        else:
            lists.add_leads(ws, target, lead_ids)
            if action == "move_to_list" and from_list_id and str(from_list_id) != str(target.id):
                lists.remove_leads(ws, lists.require(ws, from_list_id), lead_ids)
    record(ws, actor, f"lead.bulk_{action}", None, {"count": len(rows)})
    invalidate(ws)
    return {"affected": len(rows), "errors": errors}


def export_csv(ws, queryset):
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["first_name", "last_name", "email", "email_status", "job_title", "phone", "linkedin_url",
                     "company_name", "company_domain", "industry", "geography", "employee_count", "status",
                     "score", "fit_score", "tags", "source", "created_at"])
    for lead in queryset[:50000]:
        c, co = lead.contact, lead.company or (lead.contact.company if lead.contact else None)
        writer.writerow([cell(v) for v in (
            c and c.first_name, c and c.last_name, c and c.email, c and c.email_status, c and c.job_title,
            c and c.phone, c and c.linkedin_url, co and co.name, co and co.normalized_domain,
            co and co.industry, co and co.geography, co and co.employee_count, lead.status, lead.score,
            lead.fit_score, "; ".join(lead.tags), lead.source, lead.created_at.isoformat())])
    return out.getvalue()


def coverage(ws):
    """Share of leads that have each enrichable field (FR-ENR-07)."""
    total = Lead.objects.filter(workspace_id=ws.id).count()
    checks = {
        "verified_email": Q(contact__email_status="valid", contact__email__isnull=False),
        "phone": ~Q(contact__phone="") & Q(contact__isnull=False),
        "job_title": ~Q(contact__job_title="") & Q(contact__isnull=False),
        "linkedin_url": ~Q(contact__linkedin_url="") & Q(contact__isnull=False),
        "company_size": Q(company__employee_count__isnull=False),
        "industry": ~Q(company__industry="") & Q(company__isnull=False),
        "geography": ~Q(company__geography="") & Q(company__isnull=False),
    }
    counts = Lead.objects.filter(workspace_id=ws.id).aggregate(
        **{name: Count("id", filter=cond) for name, cond in checks.items()})
    return {name: round(100 * n / total, 1) if total else 0.0 for name, n in counts.items()}


def verified_count(ws):
    """Leads whose contact has a verified email, however it was verified."""
    return Lead.objects.filter(workspace_id=ws.id, contact__email_status="valid").count()


def contact_ids_with_leads(ws, contact_ids) -> set:
    return set(Lead.objects.filter(workspace_id=ws.id, contact_id__in=list(contact_ids))
               .values_list("contact_id", flat=True))


def created_since(ws, since) -> int:
    return Lead.objects.filter(workspace_id=ws.id, created_at__gte=since).count()


def export_tables(ws):
    """This module's part of the workspace data export (no secrets)."""
    from shared.export import rows

    from . import models as m
    return {
        "leads": rows(m.Lead, ws, "company contact icp_version owner status fit_score engagement_score score tags source updated_at"),
    }


def count_in_deals(ws, contact_ids):
    """Leads that reached the deal stage: their contact is on a deal, or they were won."""
    return Lead.objects.filter(Q(contact_id__in=contact_ids) | Q(status="won"), workspace_id=ws.id).count()
