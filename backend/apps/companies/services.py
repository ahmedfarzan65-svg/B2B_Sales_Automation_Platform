"""CompanyService: companies, provenance and custom fields (FR-DAT-01, FR-DAT-05, FR-ICP-06).

Provenance helpers here are shared with contacts through this service module (NFR-MNT-01).
"""
import csv
import difflib
import hashlib
import io
import json
import re
import uuid
from datetime import date
from urllib.parse import urlparse

from django.db import IntegrityError, transaction
from django.db.models import Count, ProtectedError, Q
from django.db.models.functions import Lower
from django.utils import timezone

from shared import cache
from shared.csvsafe import cell
from shared.errors import Conflict, Invalid, NotFound, RuleFailed

from .models import Company, CustomFieldDefinition, FieldProvenance

FIELDS = ("name", "website_url", "industry", "employee_count", "geography", "revenue_band", "description")
_LIMITS = {"name": 200, "industry": 100, "geography": 100, "revenue_band": 40, "website_url": 500,
           "description": 5000}
_DOMAIN = re.compile(r"^(?=.{4,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+([a-z]{2,63}|xn--[a-z0-9-]{2,59})$")
FREE_EMAIL_DOMAINS = frozenset("gmail.com googlemail.com yahoo.com hotmail.com outlook.com live.com aol.com "
                               "icloud.com me.com proton.me protonmail.com gmx.com mail.com yandex.com".split())
ORDERING = {"name", "-name", "created_at", "-created_at", "employee_count", "-employee_count",
            "updated_at", "-updated_at"}


def valid_uuid(value):
    try:
        return uuid.UUID(str(value))
    except (ValueError, TypeError, AttributeError):
        return None


def normalize_domain(value):
    """'https://www.Acme.com/about' -> 'acme.com'; None when it is not a public-looking domain."""
    text = str(value or "").strip().lower()
    if not text or " " in text or "@" in text:
        return None
    try:
        host = urlparse(text if "://" in text else f"//{text}").hostname or ""
        host = host.rstrip(".").encode("idna").decode()
    except (ValueError, UnicodeError):
        return None
    host = host[4:] if host.startswith("www.") else host
    return host if _DOMAIN.match(host) else None


def clean_data(data):
    """Validate and truncate untrusted company data."""
    out = {}
    for key in FIELDS:
        value = data.get(key)
        if value is None or value == "":
            continue
        if key == "employee_count":
            try:
                number = int(float(str(value).replace(",", "").strip()))
            except (ValueError, OverflowError):
                raise Invalid("Employee count must be a whole number.", fields={key: ["Must be a number."]})
            if not 0 <= number <= 10_000_000:
                raise Invalid("Employee count is out of range.", fields={key: ["Out of range."]})
            out[key] = number
            continue
        text = str(value).replace("\x00", "").strip()[:_LIMITS[key]]
        if key == "website_url" and text:
            if "://" not in text:
                text = f"https://{text}"
            if urlparse(text).scheme not in ("http", "https") or not normalize_domain(text):
                raise Invalid("Enter a valid website address.", fields={key: ["Enter a valid website."]})
        if text:
            out[key] = text
    return out


def _empty(value):
    return value is None or value == ""


def _hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()


# ---- provenance (FR-DAT-05) ---------------------------------------------------------------------

def provenance_rows(ws, entity_type, entity_id, values, provider, confidence, source_url=""):
    """Unsaved rows, so bulk importers can insert them in one statement."""
    return [FieldProvenance(workspace=ws, entity_type=entity_type, entity_id=entity_id, field_name=name[:60],
                            provider=provider[:40], source_url=source_url[:500], value_hash=_hash(value),
                            confidence=round(min(max(float(confidence), 0), 1), 2))
            for name, value in values.items()]


def record_provenance(ws, entity_type, entity_id, values, provider, confidence=1.0, source_url=""):
    FieldProvenance.objects.bulk_create(
        provenance_rows(ws, entity_type, entity_id, values, provider, confidence, source_url))


def save_provenance(rows):
    FieldProvenance.objects.bulk_create(rows, batch_size=1000)


def confidence_map(ws, entity_type, entity_ids):
    """{entity_id: {field: latest confidence}}"""
    out = {}
    rows = (FieldProvenance.objects.filter(workspace_id=ws.id, entity_type=entity_type, entity_id__in=entity_ids)
            .order_by("retrieved_at").values_list("entity_id", "field_name", "confidence"))
    for entity_id, name, conf in rows:
        out.setdefault(entity_id, {})[name] = float(conf)
    return out


def provenance(ws, entity_type, entity_id):
    rows = FieldProvenance.objects.filter(workspace_id=ws.id, entity_type=entity_type,
                                          entity_id=entity_id).order_by("-retrieved_at")[:200]
    return [{"field": r.field_name, "provider": r.provider, "confidence": float(r.confidence),
             "source_url": r.source_url, "retrieved_at": r.retrieved_at,
             "sandbox": r.provider.endswith("-sandbox")} for r in rows]


def delete_provenance(ws, entity_type, entity_ids):
    return FieldProvenance.objects.filter(workspace_id=ws.id, entity_type=entity_type,
                                          entity_id__in=list(entity_ids)).delete()[0]


def merge_values(obj, incoming, confidences, provider, confidence, mode="smart"):
    """Apply `incoming` onto obj and return {field: value} that changed.

    smart: fill blanks, or replace when the new source is at least as trusted (manual always wins).
    fill: only blanks. overwrite: everything.
    """
    changed = {}
    for name, value in incoming.items():
        current = getattr(obj, name)
        if current == value or _empty(value):
            continue
        trusted = provider == "manual" or confidence >= confidences.get(name, 1.0)
        if _empty(current) or mode == "overwrite" or (mode == "smart" and trusted):
            setattr(obj, name, value)
            changed[name] = value
    return changed


# ---- custom fields (S1) -------------------------------------------------------------------------

def custom_definitions(ws, entity_type):
    return list(CustomFieldDefinition.objects.filter(workspace_id=ws.id, entity_type=entity_type).order_by("key"))


def define_custom_field(ws, *, entity_type, key, label, field_type="text"):
    if entity_type not in ("company", "contact"):
        raise Invalid("Custom fields apply to companies or contacts.")
    if field_type not in ("text", "number", "date", "bool"):
        raise Invalid("Unknown field type.")
    if not re.match(r"^[a-z][a-z0-9_]{0,39}$", key or ""):
        raise Invalid("Use lowercase letters, digits and underscores for the key.",
                      fields={"key": ["Lowercase letters, digits, underscores."]})
    if CustomFieldDefinition.objects.filter(workspace=ws, entity_type=entity_type).count() >= 50:
        raise RuleFailed("A workspace can have up to 50 custom fields per record type.")
    if CustomFieldDefinition.objects.filter(workspace=ws, entity_type=entity_type, key=key).exists():
        raise Conflict("A field with that key already exists.")
    return CustomFieldDefinition.objects.create(workspace=ws, entity_type=entity_type, key=key,
                                                label=(label or key)[:80], field_type=field_type)


def delete_custom_field(ws, field_id):
    if not CustomFieldDefinition.objects.filter(workspace=ws, id=field_id).delete()[0]:
        raise NotFound()


def validate_custom(ws, entity_type, values):
    """Coerce values against the workspace's definitions. None clears a value."""
    if not isinstance(values, dict):
        raise Invalid("Custom fields must be an object.")
    if not values:
        return {}
    defs = {d.key: d for d in custom_definitions(ws, entity_type)}
    out, errors = {}, {}
    for key, raw in values.items():
        d = defs.get(key)
        if d is None:
            errors[f"custom.{key}"] = ["Unknown custom field."]
            continue
        if raw is None or raw == "":
            out[key] = None
            continue
        try:
            if d.field_type == "number":
                number = float(str(raw).replace(",", ""))
                if number != number or number in (float("inf"), float("-inf")):
                    raise ValueError
                out[key] = int(number) if number.is_integer() else number
            elif d.field_type == "date":
                out[key] = date.fromisoformat(str(raw).strip()).isoformat()
            elif d.field_type == "bool":
                token = str(raw).strip().lower()
                if token not in ("true", "false", "yes", "no", "1", "0"):
                    raise ValueError
                out[key] = token in ("true", "yes", "1")
            else:
                out[key] = str(raw).replace("\x00", "")[:500]
        except ValueError:
            errors[f"custom.{key}"] = [f"Expected a {d.field_type} value."]
    if errors:
        raise Invalid("Check the custom fields.", fields=errors)
    return out


def merge_custom(attributes, custom):
    bucket = {**(attributes.get("custom") or {}), **custom}
    attributes["custom"] = {k: v for k, v in bucket.items() if v is not None}
    return attributes


def clean_attributes(value):
    """Free-form attributes (tech_stack, funding_stage ...) bounded in size."""
    if not isinstance(value, dict):
        raise Invalid("Attributes must be an object.")
    value = {str(k)[:60]: v for k, v in value.items() if k != "custom"}
    if len(json.dumps(value, default=str)) > 10_000:
        raise Invalid("Attributes are too large.")
    return value


# ---- companies ----------------------------------------------------------------------------------

def find_existing(ws, domain, name):
    qs = Company.objects.filter(workspace_id=ws.id)
    if domain:
        found = qs.filter(normalized_domain=domain).first()
        if found:
            return found
        # A record created from a name only gains its domain later.
        return qs.filter(name__iexact=name, normalized_domain=None).first() if name else None
    return qs.filter(name__iexact=name).order_by("created_at").first()


def _split_input(ws, data):
    domain = normalize_domain(data.get("domain") or data.get("website_url"))
    payload = dict(data)
    if not payload.get("website_url") and domain:
        payload["website_url"] = f"https://{domain}"
    values = clean_data(payload)
    attributes = clean_attributes(data.get("attributes") or {})
    custom = validate_custom(ws, "company", data.get("custom") or {})
    return domain, values, attributes, custom


@transaction.atomic
def upsert(ws, data: dict, *, provider="manual", confidence=1.0, mode="smart", source_url=""):
    """Create or enrich a company, matched by domain (then exact name). Returns (company, created)."""
    domain, values, attributes, custom = _split_input(ws, data)
    if not values.get("name"):
        if not domain:
            raise Invalid("A company needs a name or a domain.", fields={"name": ["Required."]})
    company = find_existing(ws, domain, values.get("name"))
    if company is None:
        values.setdefault("name", domain)
        company = Company(workspace=ws, normalized_domain=domain, **values)
        company.attributes = merge_custom(attributes, custom) if custom else attributes
        try:
            with transaction.atomic():
                company.save(force_insert=True)
        except IntegrityError:
            company = Company.objects.filter(workspace_id=ws.id, normalized_domain=domain).first()
            if company is None:
                raise Conflict()
        else:
            record_provenance(ws, "company", company.id,
                              {**values, **{f"attributes.{k}": v for k, v in attributes.items()}},
                              provider, confidence, source_url)
            cache.invalidate(ws.id, "companies")
            return company, True
    apply_update(ws, company, data, provider=provider, confidence=confidence, mode=mode, source_url=source_url)
    return company, False


def apply_update(ws, company, data, *, provider="manual", confidence=1.0, mode="smart", source_url=""):
    """Merge data into an existing company. Returns the changed values."""
    domain, values, attributes, custom = _split_input(ws, data)
    known = confidence_map(ws, "company", [company.id]).get(company.id, {})
    changed = merge_values(company, values, known, provider, confidence, mode)
    if domain and domain != company.normalized_domain and (not company.normalized_domain or mode == "overwrite"):
        if Company.objects.filter(workspace_id=ws.id, normalized_domain=domain).exclude(id=company.id).exists():
            raise Conflict("Another company already uses that domain.")
        company.normalized_domain = domain
        changed["normalized_domain"] = domain
    for key, value in attributes.items():
        if value not in (None, "", []) and (mode == "overwrite" or provider == "manual"
                                            or not company.attributes.get(key)):
            if company.attributes.get(key) != value:
                company.attributes[key] = value
                changed[f"attributes.{key}"] = value
    if custom:
        before = dict(company.attributes.get("custom") or {})
        merge_custom(company.attributes, custom)
        if company.attributes["custom"] != before:
            changed["custom"] = company.attributes["custom"]
    if changed:
        company.save()
        record_provenance(ws, "company", company.id, changed, provider, confidence, source_url)
        cache.invalidate(ws.id, "companies")
    return changed


def get(ws, id):
    pk = valid_uuid(id)
    return Company.objects.filter(workspace_id=ws.id, id=pk).first() if pk else None


def require(ws, id):
    company = get(ws, id)
    if company is None:
        raise NotFound()
    return company


def get_many(ws, ids):
    return list(Company.objects.filter(workspace_id=ws.id, id__in=[i for i in map(valid_uuid, ids) if i]))


def _as_list(value):
    if value in (None, ""):
        return []
    items = value if isinstance(value, (list, tuple)) else str(value).split(",")
    return [str(v).strip() for v in items if str(v).strip()]


def _as_int(value, name):
    try:
        return int(value)
    except (TypeError, ValueError):
        raise Invalid(f"{name} must be a whole number.")


def search(ws, filters: dict):
    """FR-ICP-06: firmographic, keyword and location filters."""
    f = filters or {}
    qs = Company.objects.filter(workspace_id=ws.id)
    if q := str(f.get("q") or "").strip():
        qs = qs.filter(Q(name__icontains=q) | Q(normalized_domain__icontains=q) | Q(industry__icontains=q)
                       | Q(description__icontains=q))
    for key in ("industry", "geography", "revenue_band"):
        if values := _as_list(f.get(key) or f.get({"industry": "industries", "geography": "geographies",
                                                   "revenue_band": "revenue_bands"}[key])):
            cond = Q()
            for value in values:
                cond |= Q(**{f"{key}__icontains": value})
            qs = qs.filter(cond)
    if f.get("employee_min") not in (None, "", 0):
        qs = qs.filter(employee_count__gte=_as_int(f["employee_min"], "employee_min"))
    if f.get("employee_max") not in (None, "", 0):
        qs = qs.filter(employee_count__lte=_as_int(f["employee_max"], "employee_max"))
    if keywords := _as_list(f.get("keywords")):
        cond = Q()
        for word in keywords[:20]:
            cond |= Q(name__icontains=word) | Q(description__icontains=word) | Q(industry__icontains=word)
        qs = qs.filter(cond)
    for word in _as_list(f.get("negative_keywords"))[:20]:
        qs = qs.exclude(Q(description__icontains=word) | Q(name__icontains=word) | Q(industry__icontains=word))
    if tech := _as_list(f.get("tech_stack")):
        cond = Q()
        for item in tech[:20]:
            cond |= Q(attributes__tech_stack__icontains=item)
        qs = qs.filter(cond)
    if domain := f.get("domain"):
        qs = qs.filter(normalized_domain=normalize_domain(domain) or "-")
    if f.get("ids"):
        qs = qs.filter(id__in=[i for i in map(valid_uuid, _as_list(f["ids"])) if i])
    ordering = f.get("ordering")
    return qs.order_by(ordering if str(ordering) in ORDERING else "name", "id")


def with_counts(qs):
    return qs.annotate(contact_count=Count("contacts", distinct=True))


def facets(ws):
    def load():
        base = Company.objects.filter(workspace_id=ws.id)
        names = {"industry": "industries", "geography": "geographies", "revenue_band": "revenue_bands"}
        return {plural: sorted(base.exclude(**{key: ""}).values_list(key, flat=True).order_by(key).distinct()[:500])
                for key, plural in names.items()} | {"total": base.count()}
    return cache.remember(ws.id, "companies", "facets", 120, load)


def delete(ws, company):
    from apps.leads.services import delete_company_only_leads
    try:
        with transaction.atomic():
            delete_provenance(ws, "company", [company.id])
            delete_company_only_leads(ws, company.id)
            company.delete()
    except ProtectedError:
        raise RuleFailed("This company has deals. Delete or move them first.")
    cache.invalidate(ws.id, "companies")


def set_embedding(ws, company_id, vector, model):
    Company.objects.filter(workspace_id=ws.id, id=company_id).update(embedding=vector, embedding_model=model[:60])


# ---- duplicates and merge (FR-DAT-04, fuzzy suggestions S1) --------------------------------------

_SUFFIXES = re.compile(r"\b(incorporated|inc|llc|ltd|limited|gmbh|corp|corporation|co|company|plc|pvt|sa|ag|bv)\b")


def _norm_name(name):
    return re.sub(r"[^a-z0-9]+", "", _SUFFIXES.sub("", name.lower()))


def fuzzy_pairs(rows, threshold=0.86, limit=100):
    """rows: [(id, key)]. Block on the first two characters so this stays near-linear."""
    blocks, pairs = {}, []
    for ident, key in rows:
        if key:
            blocks.setdefault(key[:2], []).append((ident, key))
    for block in blocks.values():
        block = block[:400]
        for i, (a, ka) in enumerate(block):
            matcher = difflib.SequenceMatcher(b=ka, autojunk=False)
            for b, kb in block[i + 1:]:
                matcher.set_seq1(kb)
                if matcher.real_quick_ratio() >= threshold and matcher.quick_ratio() >= threshold:
                    score = matcher.ratio()
                    if score >= threshold:
                        pairs.append((a, b, round(score, 3)))
    return sorted(pairs, key=lambda p: -p[2])[:limit]


def duplicate_suggestions(ws):
    rows = list(Company.objects.filter(workspace_id=ws.id).order_by("-created_at")[:5000])
    by_id = {r.id: r for r in rows}

    def brief(c):
        return {"id": str(c.id), "name": c.name, "domain": c.normalized_domain}
    return [{"score": s, "a": brief(by_id[a]), "b": brief(by_id[b]), "reason": "similar_name"}
            for a, b, s in fuzzy_pairs([(r.id, _norm_name(r.name)) for r in rows])]


@transaction.atomic
def merge(ws, primary_id, duplicate_ids, actor=None):
    from apps.audit.services import record
    from apps.contacts.services import move_company
    from apps.leads.services import move_company as move_lead_company
    primary = require(ws, primary_id)
    duplicates = [c for c in get_many(ws, duplicate_ids) if c.id != primary.id]
    if not duplicates:
        raise Invalid("Choose at least one other company to merge.")
    for dup in duplicates:
        move_company(ws, dup.id, primary.id)
        move_lead_company(ws, dup.id, primary.id)
        for name in FIELDS:
            if _empty(getattr(primary, name)) and not _empty(getattr(dup, name)):
                setattr(primary, name, getattr(dup, name))
        primary.attributes = {**dup.attributes, **primary.attributes}
        domain = dup.normalized_domain
        FieldProvenance.objects.filter(workspace_id=ws.id, entity_type="company",
                                       entity_id=dup.id).update(entity_id=primary.id)
        delete(ws, dup)
        if not primary.normalized_domain and domain:
            primary.normalized_domain = domain
    primary.save()
    record(ws, actor, "company.merged", primary, {"merged": [str(d) for d in duplicate_ids]})
    cache.invalidate(ws.id, "companies")
    return primary


# ---- export (FR-DAT-09) --------------------------------------------------------------------------

def export_csv(ws, filters):
    out = io.StringIO()
    writer = csv.writer(out)
    custom = [d.key for d in custom_definitions(ws, "company")]
    writer.writerow([*FIELDS, "domain", *custom])
    for c in search(ws, filters)[:50000].iterator():
        values = c.attributes.get("custom") or {}
        writer.writerow([cell(v) for v in [*[getattr(c, f) for f in FIELDS], c.normalized_domain,
                                           *[values.get(k) for k in custom]]])
    return out.getvalue()


def bulk_ensure(ws, items, *, provider, confidence=0.8, fill=True):
    """Match or create many companies with a constant number of queries.

    items: dicts accepted by `upsert` (already validated). Returns (companies aligned with items, created count).
    """
    parsed = [_split_input(ws, i) if (i.get("name") or i.get("domain") or i.get("website_url")) else None
              for i in items]
    domains = {p[0] for p in parsed if p and p[0]}
    names = {p[1]["name"].lower() for p in parsed if p and p[1].get("name")}
    base = Company.objects.filter(workspace_id=ws.id)
    by_domain = {c.normalized_domain: c for c in base.filter(normalized_domain__in=domains)}
    by_name = {}
    for c in base.annotate(low=Lower("name")).filter(low__in=names).order_by("-created_at"):
        by_name[c.low] = c
    result, new, rows, filled = [], [], [], {}
    stored = {c.id for c in [*by_domain.values(), *by_name.values()]}
    for p in parsed:
        if p is None:
            result.append(None)
            continue
        domain, values, attributes, custom = p
        key = values.get("name", "").lower()
        company = by_domain.get(domain) if domain else by_name.get(key)
        if company is None and domain and key in by_name and by_name[key].normalized_domain is None:
            company = by_name[key]
        if company is None:
            values.setdefault("name", domain)
            company = Company(workspace=ws, normalized_domain=domain, **values)
            company.attributes = merge_custom(attributes, custom) if custom else attributes
            new.append(company)
            rows += provenance_rows(ws, "company", company.id, values, provider, confidence)
            if domain:
                by_domain[domain] = company
            by_name.setdefault(values["name"].lower(), company)
        elif fill and company.id in stored:  # fill blanks only; never replace what is already known
            changed = {k: v for k, v in values.items() if _empty(getattr(company, k))}
            if domain and not company.normalized_domain:
                changed["normalized_domain"] = domain
            for name, value in changed.items():
                setattr(company, name, value)
            if changed:
                filled[company.id] = company
                rows += provenance_rows(ws, "company", company.id, changed, provider, confidence)
        result.append(company)
    Company.objects.bulk_create(new, batch_size=1000)
    if filled:
        now_ = timezone.now()
        for company in filled.values():
            company.updated_at = now_
        Company.objects.bulk_update(list(filled.values()), [*FIELDS, "normalized_domain", "updated_at"],
                                    batch_size=500)
    save_provenance(rows)
    cache.invalidate(ws.id, "companies")
    return result, len(new)


def set_column_value(ws, company_id, column_id, value):
    company = get(ws, company_id)
    if company:
        company.attributes.setdefault("columns", {})[str(column_id)] = value
        company.save(update_fields=["attributes", "updated_at"])


def export_tables(ws):
    """This module's part of the workspace data export (no secrets)."""
    from shared.export import rows

    from . import models as m
    return {
        "companies": rows(m.Company, ws, "name normalized_domain website_url industry employee_count revenue_band geography description attributes updated_at"),
        "field_provenance": rows(m.FieldProvenance, ws, "entity_type entity_id field_name provider source_url confidence retrieved_at"),
        "custom_fields": rows(m.CustomFieldDefinition, ws, "entity_type key label field_type"),
    }
