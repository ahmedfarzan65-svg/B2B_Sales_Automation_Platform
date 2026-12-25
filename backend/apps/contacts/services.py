"""ContactService (FR-DAT-01, FR-DAT-04, FR-DAT-05, FR-ENR-10) plus DSAR export/erase."""
import re

from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import IntegrityError, transaction
from django.db.models import Q

from apps.companies import services as companies
from shared import cache
from shared.errors import Conflict, Invalid, NotFound

from .models import Contact

FIELDS = ("first_name", "last_name", "job_title", "seniority", "email", "phone", "linkedin_url",
          "lawful_basis", "consent_source")
_LIMITS = {"first_name": 80, "last_name": 80, "job_title": 120, "seniority": 40, "email": 254, "phone": 32,
           "linkedin_url": 300, "lawful_basis": 30, "consent_source": 200}
EMAIL_STATUSES = ("valid", "risky", "invalid", "unknown")
ORDERING = {"created_at", "-created_at", "first_name", "-first_name", "last_name", "-last_name", "email",
            "-email", "updated_at", "-updated_at"}


def normalize_email(value):
    email = str(value or "").strip().lower()
    if not email:
        return None
    try:
        validate_email(email)
    except ValidationError:
        raise Invalid("Enter a valid email address.", fields={"email": ["invalid_format"]})
    return email[:254]


def clean_data(data):
    out = {}
    payload = dict(data)
    if payload.get("full_name") and not (payload.get("first_name") or payload.get("last_name")):
        first, _, last = str(payload["full_name"]).strip().partition(" ")
        payload["first_name"], payload["last_name"] = first, last
    for key in FIELDS:
        value = payload.get(key)
        if value is None or value == "":
            continue
        text = str(value).replace("\x00", "").strip()[:_LIMITS[key]]
        if key == "email":
            text = normalize_email(text)
        elif key == "phone" and not re.match(r"^[+()\-.\s0-9xext]{3,32}$", text):
            raise Invalid("Enter a valid phone number.", fields={"phone": ["invalid_format"]})
        elif key == "linkedin_url":
            if "://" not in text:
                text = f"https://{text}"
            if not re.match(r"^https?://([a-z]{2,3}\.)?linkedin\.com(\.example)?/", text, re.I):
                raise Invalid("Enter a LinkedIn profile URL.", fields={"linkedin_url": ["invalid_format"]})
        if text:
            out[key] = text
    return out


def get(ws, id):
    pk = companies.valid_uuid(id)
    if not pk:
        return None
    return Contact.objects.select_related("company").filter(workspace_id=ws.id, id=pk).first()


def require(ws, id):
    contact = get(ws, id)
    if contact is None:
        raise NotFound()
    return contact


def get_by_email(ws, email):
    email = str(email or "").strip().lower()
    if not email:
        return None
    return Contact.objects.select_related("company").filter(workspace_id=ws.id, email=email).first()


def get_many_by_email(ws, emails):
    rows = Contact.objects.select_related("company").filter(workspace_id=ws.id, email__in=list(emails))
    return {c.email: c for c in rows}


def find_match(ws, values, company):
    """Duplicate detection: email first, otherwise the same name at the same company."""
    if values.get("email"):
        return get_by_email(ws, values["email"])
    if company and values.get("first_name") and values.get("last_name"):
        return Contact.objects.filter(workspace_id=ws.id, company=company,
                                      first_name__iexact=values["first_name"],
                                      last_name__iexact=values["last_name"]).first()
    return None


@transaction.atomic
def upsert(ws, data: dict, *, company=None, provider="manual", confidence=1.0, mode="smart"):
    """Create or update a contact, matched by email. Returns (contact, created)."""
    values = clean_data(data)
    custom = companies.validate_custom(ws, "contact", data.get("custom") or {})
    attributes = companies.clean_attributes(data.get("attributes") or {})
    if company is None and data.get("company_id"):
        company = companies.require(ws, data["company_id"])
    if company is not None and company.workspace_id != ws.id:
        raise NotFound()
    if company is None:
        domain = companies.normalize_domain(data.get("company_domain") or data.get("domain"))
        if not domain and values.get("email"):
            guess = values["email"].rpartition("@")[2]
            domain = None if guess in companies.FREE_EMAIL_DOMAINS else companies.normalize_domain(guess)
        name = data.get("company_name")
        if name or domain:  # a work address identifies the employer
            company, _ = companies.upsert(ws, {"name": name, "domain": domain}, provider=provider,
                                          confidence=confidence, mode="fill")
    contact = find_match(ws, values, company)
    if contact is None:
        if not (values.get("email") or values.get("first_name") or values.get("last_name")):
            raise Invalid("A contact needs a name or an email address.", fields={"email": ["Required."]})
        contact = Contact(workspace=ws, company=company, **values)
        contact.attributes = companies.merge_custom(attributes, custom) if custom else attributes
        try:
            with transaction.atomic():
                contact.save(force_insert=True)
        except IntegrityError:
            contact = get_by_email(ws, values.get("email"))
            if contact is None:
                raise Conflict()
        else:
            companies.record_provenance(ws, "contact", contact.id, values, provider, confidence)
            refresh_quality(ws, contact)
            return contact, True
    apply_update(ws, contact, data, company=company, provider=provider, confidence=confidence, mode=mode)
    return contact, False


def apply_update(ws, contact, data, *, company=None, provider="manual", confidence=1.0, mode="smart",
                 source_url=""):
    """Merge data into an existing contact. Returns the changed values."""
    values = clean_data(data)
    custom = companies.validate_custom(ws, "contact", data.get("custom") or {})
    attributes = companies.clean_attributes(data.get("attributes") or {})
    known = companies.confidence_map(ws, "contact", [contact.id]).get(contact.id, {})
    new_email = values.get("email")
    if new_email and new_email != contact.email and \
            Contact.objects.filter(workspace_id=ws.id, email=new_email).exclude(id=contact.id).exists():
        raise Conflict("Another contact already uses that email address.")
    changed = companies.merge_values(contact, values, known, provider, confidence, mode)
    if "email" in changed:
        contact.email_status = "unknown"  # FR-ENR-04: a new address must be verified again
    if company is not None and contact.company_id != company.id and (contact.company_id is None
                                                                    or mode == "overwrite"):
        contact.company = company
        changed["company_id"] = str(company.id)
    for key, value in attributes.items():
        if contact.attributes.get(key) != value and value not in (None, ""):
            contact.attributes[key] = value
            changed[f"attributes.{key}"] = value
    if custom:
        before = dict(contact.attributes.get("custom") or {})
        companies.merge_custom(contact.attributes, custom)
        if contact.attributes["custom"] != before:
            changed["custom"] = contact.attributes["custom"]
    if changed:
        contact.save()
        companies.record_provenance(ws, "contact", contact.id, changed, provider, confidence, source_url)
        refresh_quality(ws, contact)
    return changed


def set_email_status(ws, contact, status, provider="verification", detail=""):
    if status not in EMAIL_STATUSES:
        raise Invalid("Unknown email status.")
    contact.email_status = status
    contact.attributes["email_check"] = {"provider": provider, "detail": detail[:120]}
    contact.save(update_fields=["email_status", "attributes", "updated_at"])
    refresh_quality(ws, contact)


def set_column_value(ws, contact_id, column_id, value):
    contact = get(ws, contact_id)
    if contact:
        contact.attributes.setdefault("columns", {})[str(column_id)] = value
        contact.save(update_fields=["attributes", "updated_at"])


def quality_score(contact, confidences):
    """FR-ENR-10: 0-100 from completeness (55), email verification (30) and source confidence (15)."""
    weights = {"email": 15, "first_name": 7, "last_name": 7, "job_title": 10, "seniority": 4, "phone": 6,
               "linkedin_url": 6}
    completeness = sum(w for f, w in weights.items() if getattr(contact, f))
    email = {"valid": 30, "risky": 15, "unknown": 5, "invalid": 0}[contact.email_status] if contact.email else 0
    trust = 15 * (sum(confidences.values()) / len(confidences)) if confidences else 0
    return round(min(completeness + email + trust, 100))


def refresh_quality(ws, contact):
    confidences = companies.confidence_map(ws, "contact", [contact.id]).get(contact.id, {})
    contact.attributes["quality_score"] = quality_score(contact, confidences)
    Contact.objects.filter(id=contact.id, workspace_id=ws.id).update(attributes=contact.attributes)


def merge_fields(contact) -> dict:
    """The only merge fields templates may use."""
    company = contact.company if contact.company_id else None
    return {"first_name": contact.first_name, "last_name": contact.last_name,
            "full_name": f"{contact.first_name} {contact.last_name}".strip(), "job_title": contact.job_title,
            "email": contact.email or "", "company_name": company.name if company else "",
            "industry": company.industry if company else "", "geography": company.geography if company else "",
            "company_domain": (company.normalized_domain or "") if company else "",
            "employee_count": str(company.employee_count) if company and company.employee_count is not None else ""}


def search(ws, filters):
    f = filters or {}
    qs = Contact.objects.filter(workspace_id=ws.id).select_related("company")
    if q := str(f.get("q") or "").strip():
        cond = Q(email__icontains=q) | Q(job_title__icontains=q) | Q(company__name__icontains=q)
        cond |= Q(first_name__icontains=q) | Q(last_name__icontains=q)
        first, _, last = q.partition(" ")
        if last:
            cond |= Q(first_name__icontains=first, last_name__icontains=last)
        qs = qs.filter(cond)
    if f.get("company_id"):
        qs = qs.filter(company_id=companies.valid_uuid(f["company_id"]) or companies.valid_uuid("0" * 32))
    if f.get("email_status"):
        qs = qs.filter(email_status__in=str(f["email_status"]).split(","))
    if f.get("seniority"):
        qs = qs.filter(seniority__in=str(f["seniority"]).split(","))
    if f.get("job_title"):
        qs = qs.filter(job_title__icontains=f["job_title"])
    if str(f.get("has_email") or "").lower() in ("true", "false"):
        qs = qs.filter(email__isnull=str(f["has_email"]).lower() == "false")
    ordering = f.get("ordering")
    return qs.order_by(ordering if ordering in ORDERING else "-created_at", "id")


def move_company(ws, from_id, to_id):
    Contact.objects.filter(workspace_id=ws.id, company_id=from_id).update(company_id=to_id)


def duplicate_suggestions(ws):
    rows = list(Contact.objects.filter(workspace_id=ws.id).select_related("company").order_by("-created_at")[:5000])
    by_id = {c.id: c for c in rows}
    # Same company (or no company) plus a near-identical name.
    keys = [(c.id, re.sub(r"[^a-z]", "", f"{c.first_name}{c.last_name}".lower())) for c in rows]

    def brief(c):
        return {"id": str(c.id), "name": f"{c.first_name} {c.last_name}".strip(), "email": c.email,
                "company": c.company.name if c.company else None}
    return [{"score": s, "a": brief(by_id[a]), "b": brief(by_id[b]), "reason": "similar_name"}
            for a, b, s in companies.fuzzy_pairs([(i, k) for i, k in keys if len(k) >= 4], 0.9, 300)
            if by_id[a].company_id == by_id[b].company_id][:100]


@transaction.atomic
def merge(ws, primary_id, duplicate_ids, actor=None):
    """FR-DAT-04: keep the primary, fill its blanks from duplicates, then remove them."""
    from apps.audit.services import record
    from apps.crm.services import merge_contact
    from apps.leads.services import merge_contact_leads
    primary = require(ws, primary_id)
    duplicates = [c for c in (get(ws, i) for i in duplicate_ids) if c and c.id != primary.id]
    if not duplicates:
        raise Invalid("Choose at least one other contact to merge.")
    merged_ids = [str(d.id) for d in duplicates]  # ids are cleared by delete()
    for dup in duplicates:
        merge_contact_leads(ws, dup.id, primary.id)
        merge_contact(ws, dup.id, primary.id)  # deals, tasks, notes and timeline survive the delete
        inherited = {f: getattr(dup, f) for f in FIELDS if not getattr(primary, f) and getattr(dup, f)}
        status = dup.email_status
        attributes = {**dup.attributes, **primary.attributes}
        company_id = primary.company_id or dup.company_id
        companies.delete_provenance(ws, "contact", [dup.id])
        dup.delete()  # first, so the unique email can move
        for name, value in inherited.items():
            setattr(primary, name, value)
        if "email" in inherited:
            primary.email_status = status
        primary.company_id, primary.attributes = company_id, attributes
    primary.save()
    refresh_quality(ws, primary)
    record(ws, actor, "contact.merged", primary, {"merged": merged_ids})
    cache.invalidate(ws.id, "leads")
    return primary


def export_data(ws, email) -> dict:
    """DSAR access: everything Owner DATA holds about an address."""
    from apps.enrichment.services import results_for_leads
    from apps.leads.services import export_for_contact
    contact = get_by_email(ws, email)
    if contact is None:
        return {"email": str(email or "").strip().lower(), "contact": None}
    leads = export_for_contact(ws, contact.id)
    return {
        "email": contact.email,
        "contact": {**{f: getattr(contact, f) for f in FIELDS}, "id": str(contact.id),
                    "email_status": contact.email_status, "attributes": contact.attributes,
                    "created_at": contact.created_at.isoformat()},
        "company": contact.company.name if contact.company else None,
        "provenance": [{**p, "retrieved_at": p["retrieved_at"].isoformat()}
                       for p in companies.provenance(ws, "contact", contact.id)],
        "leads": leads,
        "enrichment": results_for_leads(ws, [lead["id"] for lead in leads]),
    }


@transaction.atomic
def erase(ws, email, actor) -> int:
    """DSAR deletion. Removes the person and copies of their data. Returns records removed.
    The suppression entry (owned by compliance) is intentionally kept so they are never re-contacted."""
    from apps.audit.services import record
    from apps.enrichment.services import erase_person
    from apps.leads.services import erase_import_rows, export_for_contact
    email = str(email or "").strip().lower()
    if not email:
        return 0
    contact = get_by_email(ws, email)
    count = erase_import_rows(ws, email)
    lead_ids = [lead["id"] for lead in export_for_contact(ws, contact.id)] if contact else []
    count += erase_person(ws, email, lead_ids)
    if contact:
        count += companies.delete_provenance(ws, "contact", [contact.id])
        count += contact.delete()[0]  # leads, list items, consents, tasks and messages cascade
        cache.invalidate(ws.id, "leads")
    record(ws, actor, "privacy.contact_erased", None, {"records": count})
    return count


def bulk_create_new(ws, items, *, provider, confidence=0.8):
    """items: (values from clean_data, company|None, custom dict). Caller has already excluded duplicates."""
    contacts, rows = [], []
    for values, company, custom in items:
        contact = Contact(workspace=ws, company=company, **values)
        if custom:
            contact.attributes = companies.merge_custom({}, custom)
        contact.attributes["quality_score"] = quality_score(contact, {k: confidence for k in values})
        contacts.append(contact)
        rows += companies.provenance_rows(ws, "contact", contact.id, values, provider, confidence)
    Contact.objects.bulk_create(contacts, batch_size=1000)
    companies.save_provenance(rows)
    return contacts


def purge_stale(ws, before) -> int:
    """FR-CMP-07: remove people untouched since `before`, unless they belong to a deal.
    Suppression entries live in compliance and survive, so opt-outs are still honoured."""
    from apps.crm.services import contact_ids_on_deals
    stale = list(Contact.objects.filter(workspace_id=ws.id, updated_at__lt=before)
                 .exclude(id__in=contact_ids_on_deals(ws))
                 .exclude(leads__updated_at__gte=before).values_list("id", flat=True)[:5000])
    if not stale:
        return 0
    companies.delete_provenance(ws, "contact", stale)
    Contact.objects.filter(workspace_id=ws.id, id__in=stale).delete()
    cache.invalidate(ws.id, "leads")
    return len(stale)


def role_rows(ws, company_ids):
    """Role and verification fields of the contacts at these companies (market-size preview)."""
    return list(Contact.objects.filter(workspace_id=ws.id, company_id__in=list(company_ids))
                .values("id", "job_title", "seniority", "email", "email_status"))


def export_tables(ws):
    """This module's part of the workspace data export (no secrets)."""
    from shared.export import rows

    from . import models as m
    return {
        "contacts": rows(m.Contact, ws, "company first_name last_name job_title seniority email email_status phone linkedin_url lawful_basis consent_source attributes updated_at"),
    }
