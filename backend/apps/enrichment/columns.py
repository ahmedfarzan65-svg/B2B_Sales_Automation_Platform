"""Enrichment grid columns: formula, ai, http and lookup (S1)."""
import json
import re
from urllib.parse import quote, urlparse

from django.db import transaction

from apps.companies import services as companies
from apps.contacts import services as contacts
from apps.leads import services as leads
from shared import outbox, safehttp
from shared.errors import APIError, Invalid, NotFound, RuleFailed

from .formula import FormulaError, _eval, compile_formula
from .models import EnrichmentColumn

KINDS = ("formula", "ai", "http", "lookup")
MAX_COLUMNS = 30
SYNC_LIMIT = 50
REMOTE_SYNC_LIMIT = 10  # http and ai columns call out once per lead
MAX_RUN = 1000
BASE_NAMES = ("first_name", "last_name", "full_name", "job_title", "email", "company_name", "industry",
              "geography", "company_domain", "employee_count", "phone", "linkedin_url", "seniority",
              "email_status", "lead_status", "score", "revenue_band", "description")
_PLACEHOLDER = re.compile(r"\{([a-z][a-z0-9_]{0,50})\}")


def available_names(ws):
    custom = [f"custom_{d.key}" for entity in ("contact", "company")
              for d in companies.custom_definitions(ws, entity)]
    return list(BASE_NAMES) + custom


def row_context(lead):
    contact, company = lead.contact, lead.company or (lead.contact.company if lead.contact else None)
    values = {name: "" for name in BASE_NAMES}
    if company:
        values.update(company_name=company.name, industry=company.industry, geography=company.geography,
                      company_domain=company.normalized_domain or "", revenue_band=company.revenue_band,
                      description=company.description,
                      employee_count=company.employee_count if company.employee_count is not None else "")
        values.update({f"custom_{k}": v for k, v in (company.attributes.get("custom") or {}).items()})
    if contact:
        merged = contacts.merge_fields(contact)
        values.update({k: merged[k] for k in ("first_name", "last_name", "full_name", "job_title", "email")})
        values.update(phone=contact.phone, linkedin_url=contact.linkedin_url, seniority=contact.seniority,
                      email_status=contact.email_status)
        values.update({f"custom_{k}": v for k, v in (contact.attributes.get("custom") or {}).items()})
    values.update(lead_status=lead.status, score=float(lead.score))
    return values


def _validate(ws, kind, config):
    if not isinstance(config, dict):
        raise Invalid("Column settings must be an object.", fields={"config": ["Invalid."]})
    names = available_names(ws)

    def bad(key, message):
        return Invalid(message, fields={f"config.{key}": [message]})
    if kind == "formula":
        compile_formula(config.get("expression"), names=set(names))
        return {"expression": config["expression"].strip()}
    if kind == "ai":
        prompt = str(config.get("prompt") or "").strip()
        if not prompt or len(prompt) > 1000:
            raise bad("prompt", "Write an instruction of up to 1000 characters.")
        return {"prompt": prompt}
    if kind == "http":
        url = str(config.get("url") or "").strip()
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https") or not parsed.hostname or "{" in parsed.netloc or len(url) > 500:
            raise bad("url", "Give a fixed public http(s) host; fields may appear in the path or query.")
        unknown = [n for n in _PLACEHOLDER.findall(url) if n not in names]
        if unknown:
            raise bad("url", f"Unknown field: {unknown[0]}.")
        return {"url": url, "json_path": str(config.get("json_path") or "")[:200]}
    if kind == "lookup":
        entity, field = config.get("entity"), str(config.get("field") or "")
        allowed = {"company": set(companies.FIELDS) | {"tech_stack", "funding_stage"},
                   "contact": set(contacts.FIELDS) | {"email_status"}}
        custom = {d.key for d in companies.custom_definitions(ws, entity)} if entity in allowed else set()
        if entity not in allowed or (field not in allowed[entity] and field not in custom):
            raise bad("field", "Choose a company or contact field.")
        return {"entity": entity, "field": field}
    raise Invalid("Unknown column type.", fields={"kind": ["Unknown."]})


def create(ws, actor, *, name, kind, config):
    from apps.audit.services import record
    if EnrichmentColumn.objects.filter(workspace_id=ws.id).count() >= MAX_COLUMNS:
        raise RuleFailed(f"A workspace can have up to {MAX_COLUMNS} columns.")
    column = EnrichmentColumn.objects.create(workspace=ws, name=name[:80], kind=kind,
                                             config=_validate(ws, kind, config))
    record(ws, actor, "enrichment_column.created", column, {"kind": kind})
    return column


def require(ws, column_id):
    pk = companies.valid_uuid(column_id)
    column = EnrichmentColumn.objects.filter(workspace_id=ws.id, id=pk).first() if pk else None
    if column is None:
        raise NotFound("That column was not found.")
    return column


def _lookup_value(lead, config):
    contact, company = lead.contact, lead.company or (lead.contact.company if lead.contact else None)
    record = company if config["entity"] == "company" else contact
    if record is None:
        return ""
    field = config["field"]
    if field in ("tech_stack", "funding_stage"):
        value = record.attributes.get(field, "")
    elif hasattr(record, field):
        value = getattr(record, field)
    else:
        value = (record.attributes.get("custom") or {}).get(field, "")
    return ", ".join(map(str, value)) if isinstance(value, list) else ("" if value is None else value)


def _http_value(config, context):
    url = _PLACEHOLDER.sub(lambda m: quote(str(context.get(m.group(1), "")), safe=""), config["url"])
    status, _, body, _ = safehttp.request("GET", url, max_bytes=200_000)
    if status != 200:
        raise FormulaError(f"The server answered {status}.")
    text = body.decode("utf-8", "replace")
    if not config["json_path"]:
        return text[:500]
    try:
        value = json.loads(text)
        for part in config["json_path"].split("."):
            value = value[int(part)] if isinstance(value, list) else value[part]
    except (ValueError, KeyError, IndexError, TypeError):
        raise FormulaError("The path was not found in the response.")
    return (json.dumps(value) if isinstance(value, (dict, list)) else str(value))[:500]


def _ai_value(ws, column, context):
    from apps.ai_gateway.services import complete
    facts = {k: v for k, v in context.items() if v not in ("", None) and k not in ("email", "phone")}

    def fallback():
        filled = _PLACEHOLDER.sub(lambda m: str(context.get(m.group(1), "")), column.config["prompt"])
        who = context.get("full_name") or context.get("company_name") or "This lead"
        detail = ", ".join(str(context[k]) for k in ("job_title", "company_name", "industry") if context.get(k))
        return {"value": f"{filled.strip()} | {who}{': ' + detail if detail else ''}"[:500]}
    result = complete(ws, purpose="column", run_id=None,
                      instructions=f"{column.config['prompt']}\nReply with JSON: {{\"value\": \"short answer\"}}.",
                      data=json.dumps(facts, default=str), fallback=fallback)
    return str(result.output.get("value", ""))[:500]


def compute(ws, column, lead):
    """{"value": ...} or {"error": "..."} for one lead."""
    context = row_context(lead)
    try:
        if column.kind == "formula":
            tree = compile_formula(column.config["expression"])
            return {"value": _eval(tree.body, context)}
        if column.kind == "lookup":
            return {"value": _lookup_value(lead, column.config)}
        if column.kind == "http":
            return {"value": _http_value(column.config, context)}
        return {"value": _ai_value(ws, column, context)}
    except FormulaError as exc:
        return {"error": str(exc)[:200]}
    except APIError as exc:
        return {"error": str(exc.detail)[:200]}


def _save(ws, lead, column, value):
    if lead.contact_id:
        contacts.set_column_value(ws, lead.contact_id, column.id, value)
    elif lead.company_id:
        companies.set_column_value(ws, lead.company_id, column.id, value)


@transaction.atomic
def apply(ws, column, lead_ids):
    rows = leads.get_many(ws, lead_ids)
    errors = 0
    for lead in rows:
        value = compute(ws, column, lead)
        errors += "error" in value
        _save(ws, lead, column, value)
    return {"processed": len(rows), "errors": errors}


@transaction.atomic
def run(ws, column, *, lead_ids=None, lead_list_id=None):
    if lead_list_id:
        from apps.lists import services as lists
        ids = lists.lead_ids(ws, lists.require(ws, lead_list_id))
    else:
        ids = [r.id for r in leads.get_many(ws, lead_ids or [])]
    if not ids:
        raise RuleFailed("There are no leads to run this column on.")
    if len(ids) > MAX_RUN:
        raise RuleFailed(f"A column run is limited to {MAX_RUN} leads.")
    size = REMOTE_SYNC_LIMIT if column.kind in ("http", "ai") else SYNC_LIMIT
    if len(ids) <= size:
        return {"status": "completed", **apply(ws, column, ids)}
    for start in range(0, len(ids), size):
        outbox.emit(ws.id, "enrichment.column", column, {
            "column_id": str(column.id), "lead_ids": [str(i) for i in ids[start:start + size]]})
    return {"status": "queued", "processed": 0, "errors": 0, "total": len(ids)}


def value_for(lead, column_id):
    contact, company = lead.contact, lead.company
    holder = contact if contact else company
    return (holder.attributes.get("columns") or {}).get(str(column_id)) if holder else None
