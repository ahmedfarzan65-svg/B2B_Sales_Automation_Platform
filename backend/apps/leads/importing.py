"""ImportService: CSV/XLSX parsing, preview and commit (FR-DAT-02, FR-DAT-03, FR-DAT-04; S1 XLSX).

Uploaded files are untrusted: size, row and column limits apply and nothing is ever evaluated.
"""
import csv
import io
import json
import re
import zipfile
from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.companies import services as companies
from apps.contacts import services as contacts
from shared.errors import APIError, Invalid, NotFound, RuleFailed
from shared.models import OutboxEvent

from .models import ImportPreview, Lead

PREVIEW_TTL = timedelta(minutes=30)
MAX_COLUMNS = 100
MAX_REPORTED_ERRORS = 1000
DEDUPE_MODES = ("merge_review", "skip", "merge", "overwrite")
COMPANY_TARGETS = ("company_name", "company_domain", "website_url", "industry", "employee_count",
                   "geography", "revenue_band", "description")
CONTACT_TARGETS = ("first_name", "last_name", "full_name", "job_title", "seniority", "email", "phone",
                   "linkedin_url", "lawful_basis", "consent_source")
TARGETS = COMPANY_TARGETS + CONTACT_TARGETS + ("tags",)
ALIASES = {
    "company_name": "company companyname organization organisation account accountname",
    "company_domain": "domain companydomain",
    "website_url": "website url websiteurl companywebsite",
    "employee_count": "employees employeecount headcount companysize size",
    "geography": "country location region geography",
    "revenue_band": "revenue revenueband",
    "first_name": "firstname givenname",
    "last_name": "lastname surname familyname",
    "full_name": "name fullname contactname contact",
    "job_title": "title jobtitle position role",
    "email": "email emailaddress workemail mail",
    "phone": "phone phonenumber mobile telephone",
    "linkedin_url": "linkedin linkedinurl linkedinprofile",
    "lawful_basis": "lawfulbasis",
    "consent_source": "consentsource",
}
_ALIAS = {alias: target for target, names in ALIASES.items() for alias in names.split()}


def parse_upload(upload):
    """Returns (headers, rows as lists of strings)."""
    name = (getattr(upload, "name", "") or "upload.csv").lower()
    if upload.size > settings.MAX_IMPORT_BYTES:
        raise Invalid("The file is larger than 5 MB.", fields={"file": ["Too large."]})
    raw = upload.read()
    if name.endswith(".xlsx"):
        table = _read_xlsx(raw)
    elif name.endswith((".csv", ".txt", ".tsv")):
        table = _read_csv(raw)
    else:
        raise Invalid("Upload a .csv or .xlsx file.", fields={"file": ["Unsupported file type."]})
    if not table:
        raise Invalid("The file is empty.")
    headers = [str(h).strip()[:100] for h in table[0]]
    if not any(headers):
        raise Invalid("The first row must contain column names.")
    if len(headers) > MAX_COLUMNS:
        raise Invalid(f"Files can have at most {MAX_COLUMNS} columns.")
    if len(set(h for h in headers if h)) != len([h for h in headers if h]):
        raise Invalid("Column names must be unique.")
    return headers, table[1:]


def _check_rows(table):
    if len(table) > settings.MAX_IMPORT_ROWS + 1:
        raise Invalid(f"Files can have at most {settings.MAX_IMPORT_ROWS} rows.")


def _read_csv(raw):
    if b"\x00" in raw:
        raise Invalid("That file is not a text CSV.")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252", "replace")
    first = text.split("\n", 1)[0]
    delimiter = max((",", ";", "\t"), key=first.count)
    table = []
    try:
        for row in csv.reader(io.StringIO(text, newline=""), delimiter=delimiter):
            table.append(row)
            _check_rows(table)
    except csv.Error:
        raise Invalid("The CSV file could not be read. Check the quoting.")
    return table


def _read_xlsx(raw):
    from openpyxl import load_workbook
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            if sum(i.file_size for i in archive.infolist()) > 50 * 1024 * 1024:
                raise Invalid("The spreadsheet expands to more than 50 MB.")
        book = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
        table = []
        for row in book.worksheets[0].iter_rows(values_only=True, max_col=MAX_COLUMNS + 1):
            cells = ["" if v is None else (str(int(v)) if isinstance(v, float) and v.is_integer() else str(v))
                     for v in row]
            table.append(cells)
            _check_rows(table)
        book.close()
    except APIError:
        raise
    except Exception:
        raise Invalid("That file is not a readable .xlsx workbook.")
    while table and not any(table[-1]):
        table.pop()
    if table:
        while table[0] and not table[0][-1]:
            table[0].pop()
    return table


def suggest_mapping(headers):
    out, used = {}, set()
    for header in headers:
        key = re.sub(r"[^a-z0-9]", "", header.lower())
        target = header if header in TARGETS else _ALIAS.get(key) or next(
            (t for t in TARGETS if t.replace("_", "") == key), None)
        if target and target not in used:
            out[header] = target
            used.add(target)
    return out


def read_mapping(ws, headers, mapping, targets=TARGETS):
    if mapping in (None, ""):
        return {h: t for h, t in suggest_mapping(headers).items() if t in targets}
    if isinstance(mapping, str):
        try:
            mapping = json.loads(mapping)
        except ValueError:
            raise Invalid("The column mapping is not valid JSON.", fields={"mapping": ["Invalid JSON."]})
    if not isinstance(mapping, dict):
        raise Invalid("The column mapping must be an object.", fields={"mapping": ["Invalid."]})
    custom = {f"custom.{d.key}" for d in companies.custom_definitions(ws, "contact")}
    out = {}
    for header, target in mapping.items():
        if not target:
            continue
        if header not in headers:
            raise Invalid(f"Column '{header}' is not in the file.", fields={"mapping": ["Unknown column."]})
        if target not in targets and target not in custom:
            raise Invalid(f"'{target}' is not a field.", fields={"mapping": ["Unknown field."]})
        if target in out.values():
            raise Invalid(f"'{target}' is mapped twice.", fields={"mapping": ["Duplicate field."]})
        out[header] = target
    return out


def _split_row(ws, record):
    """One mapped row -> ({company input}, {contact values}, custom, tags). Raises Invalid with fields."""
    company = {k: record[k] for k in COMPANY_TARGETS if record.get(k)}
    if company.get("company_name"):
        company["name"] = company.pop("company_name")
    if company.get("company_domain"):
        company["domain"] = company.pop("company_domain")
        if not companies.normalize_domain(company["domain"]):
            raise Invalid("invalid domain", fields={"company_domain": ["invalid_format"]})
    companies.clean_data(company)
    values = contacts.clean_data({k: record[k] for k in CONTACT_TARGETS if record.get(k)})
    custom = companies.validate_custom(ws, "contact", {
        k[7:]: v for k, v in record.items() if k.startswith("custom.") and v})
    tags = [t.strip()[:40] for t in re.split(r"[;,|]", record.get("tags", "")) if t.strip()][:20]
    if company and not (company.get("name") or company.get("domain")) and company.get("website_url"):
        company["domain"] = companies.normalize_domain(company["website_url"])
    email = values.get("email")
    if not (company.get("name") or company.get("domain")):
        guess = email.rpartition("@")[2] if email else None
        if guess and guess not in companies.FREE_EMAIL_DOMAINS and companies.normalize_domain(guess):
            company["domain"] = companies.normalize_domain(guess)
        else:
            company = {}
    if not (email or values.get("first_name") or values.get("last_name") or company):
        raise Invalid("empty row", fields={"email": ["An email, person or company is required."]})
    return company, values, custom, tags


def _records(headers, rows, mapping):
    for number, row in enumerate(rows, start=2):
        if not any(str(c).strip() for c in row):
            continue
        yield number, {target: str(row[i]).strip() for i, header in enumerate(headers)
                       if (target := mapping.get(header)) and i < len(row)}


def _field_errors(number, exc):
    if exc.fields:
        return [{"row": number, "field": f, "reason": str(r[0] if isinstance(r, list) else r)}
                for f, r in exc.fields.items()]
    return [{"row": number, "field": None, "reason": str(exc.detail)}]


@transaction.atomic
def preview(ws, user, upload, mapping=None):
    """Validates and stores the parsed rows. No company, contact or lead is created."""
    headers, rows = parse_upload(upload)
    mapping = read_mapping(ws, headers, mapping)
    valid, errors, seen, duplicates, total = [], [], {}, 0, 0
    for number, record in _records(headers, rows, mapping):
        total += 1
        try:
            _split_row(ws, record)
        except Invalid as exc:
            errors += _field_errors(number, exc)
            continue
        email = record.get("email", "").lower()
        if email and email in seen:
            duplicates += 1
            first = seen[email]
            for key, value in record.items():  # fill blanks from the repeated row
                first["data"].setdefault(key, value)
                first["data"][key] = first["data"][key] or value
            continue
        item = {"row": number, "data": record}
        if email:
            seen[email] = item
        valid.append(item)
    existing = contacts.get_many_by_email(ws, seen)
    for item in valid:
        item["existing"] = item["data"].get("email", "").lower() in existing
    duplicates += sum(item["existing"] for item in valid)
    rejected = len({e["row"] for e in errors})
    record_ = ImportPreview.objects.create(
        workspace=ws, created_by=user, filename=upload.name[:200], mapping=mapping, valid_rows=valid,
        errors=errors[:MAX_REPORTED_ERRORS], total_rows=total, duplicate_rows=duplicates,
        expires_at=timezone.now() + PREVIEW_TTL)
    return {"preview_id": str(record_.id), "filename": record_.filename, "headers": headers, "mapping": mapping,
            "suggested_mapping": suggest_mapping(headers), "targets": list(TARGETS), "total_rows": total,
            "valid_rows": len(valid), "rejected_rows": rejected, "duplicate_rows": duplicates,
            "errors": errors[:200], "sample": valid[:20], "expires_at": record_.expires_at}


def commit(ws, user, preview_id, *, dedupe_mode="merge_review", list_id=None, list_name=None, tags=(),
           purchased=False, icp_version_id=None, actor=None):
    from apps.audit.services import record as audit
    from apps.icp.services import fit_scores_for
    from apps.lists import services as lists

    from .services import combine_score, invalidate
    if dedupe_mode not in DEDUPE_MODES:
        raise Invalid("Unknown dedupe mode.", fields={"dedupe_mode": ["Unknown."]})
    with transaction.atomic():
        pk = companies.valid_uuid(preview_id)
        prev = (ImportPreview.objects.select_for_update()
                .filter(workspace_id=ws.id, id=pk, created_by=user).first()) if pk else None
        if prev is None:
            raise NotFound("That import preview was not found.")
        if prev.status == "committed":
            return prev.result  # idempotent retry
        if prev.status != "preview" or prev.expires_at < timezone.now():
            raise RuleFailed("This preview has expired. Upload the file again.", code="preview_expired")

        errors, conflicts, rows = [], [], []
        for item in prev.valid_rows:
            try:
                rows.append((item["row"], *_split_row(ws, item["data"])))
            except Invalid as exc:  # e.g. a custom field was changed after the preview
                errors += _field_errors(item["row"], exc)
        company_list, companies_created = companies.bulk_ensure(
            ws, [r[1] for r in rows], provider="csv_import", fill=dedupe_mode != "skip")
        existing = contacts.get_many_by_email(ws, [r[2]["email"] for r in rows if r[2].get("email")])

        new, matched, company_only = [], [], []
        for (number, _, values, custom, row_tags), company in zip(rows, company_list):
            contact = existing.get(values.get("email"))
            if contact is None and not values.get("email") and (values.get("first_name")
                                                                or values.get("last_name")):
                contact = contacts.find_match(ws, values, company)
            if contact is not None:
                matched.append((number, contact, company, values, custom, row_tags))
            elif values.get("email") or values.get("first_name") or values.get("last_name"):
                new.append((number, values, company, custom, row_tags))
            elif company is not None:
                company_only.append((company, row_tags))

        created_contacts = contacts.bulk_create_new(
            ws, [(v, c, cu) for _, v, c, cu, _ in new], provider="csv_import")
        targets = [(c, c.company, n[4]) for c, n in zip(created_contacts, new)]

        updated = skipped = 0
        for number, contact, company, values, custom, row_tags in matched:
            if dedupe_mode == "skip":
                skipped += 1
                continue
            if dedupe_mode == "merge_review":
                for field, value in values.items():
                    current = getattr(contact, field)
                    if current and current != value and field != "email":
                        conflicts.append({"row": number, "contact_id": str(contact.id), "field": field,
                                          "current": current, "incoming": value})
            mode = "overwrite" if dedupe_mode == "overwrite" else "fill"
            try:
                with transaction.atomic():
                    if contacts.apply_update(ws, contact, {**values, "custom": custom}, company=company,
                                             provider="csv_import", confidence=0.8, mode=mode):
                        updated += 1
            except (APIError, IntegrityError) as exc:
                errors.append({"row": number, "field": None,
                               "reason": str(getattr(exc, "detail", "conflicts with another record"))})
                continue
            targets.append((contact, contact.company, row_tags))

        all_tags = [str(t).strip()[:40] for t in tags if str(t).strip()]
        lead_by_contact = {lead.contact_id: lead for lead in Lead.objects.filter(
            workspace_id=ws.id, contact_id__in=[t[0].id for t in targets])}
        company_leads = {lead.company_id: lead for lead in Lead.objects.filter(
            workspace_id=ws.id, contact=None, company_id__in=[c.id for c, _ in company_only])}
        fits = fit_scores_for(ws, icp_version_id, [c for _, c, _ in targets if c] + [c for c, _ in company_only])
        new_leads, all_leads = [], []
        for contact, company, row_tags in targets + [(None, c, t) for c, t in company_only]:
            lead = lead_by_contact.get(contact.id) if contact else company_leads.get(company.id)
            merged_tags = sorted({*all_tags, *row_tags, *(lead.tags if lead else [])})
            if lead is None:
                fit = fits.get(company.id, 0) if company else 0
                lead = Lead(workspace=ws, contact=contact, company=company, tags=merged_tags, source="import",
                            icp_version_id=icp_version_id or None, fit_score=fit, score=combine_score(fit, 0))
                new_leads.append(lead)
                (lead_by_contact if contact else company_leads)[contact.id if contact else company.id] = lead
            elif merged_tags != lead.tags:
                lead.tags = merged_tags
                lead.save(update_fields=["tags", "updated_at"])
            all_leads.append(lead)
        Lead.objects.bulk_create(new_leads, batch_size=1000)
        OutboxEvent.objects.bulk_create([OutboxEvent(
            workspace=ws, event_type="lead.created", aggregate_type="Lead", aggregate_id=lead.id,
            payload={"lead_id": str(lead.id)}) for lead in new_leads], batch_size=1000)

        target_list = None
        if list_id:
            target_list = lists.require(ws, list_id)
        elif list_name:
            target_list = lists.get_or_create_static(ws, str(list_name)[:120], actor=actor or user)
        if target_list is not None:
            lists.add_leads(ws, target_list, [lead.id for lead in all_leads])
            if purchased:
                lists.flag_purchased(ws, target_list)  # FR-CMP-08

        prev.status = "committed"
        prev.result = {"preview_id": str(prev.id), "created_leads": len(new_leads),
                       "created_contacts": len(created_contacts), "created_companies": companies_created,
                       "updated": updated, "skipped": skipped, "rejected_rows": len({e["row"] for e in errors})
                       + len({e["row"] for e in prev.errors}), "errors": errors[:200],
                       "conflicts": conflicts[:200], "list_id": str(target_list.id) if target_list else None}
        prev.valid_rows = []  # personal data is not kept after commit
        prev.save(update_fields=["status", "result", "valid_rows"])
        audit(ws, actor or user, "lead.imported", prev,
              {k: prev.result[k] for k in ("created_leads", "updated", "skipped")})
        invalidate(ws)
        return prev.result


def import_companies(ws, user, upload, mapping=None):
    """POST /companies/import: companies only, with row-level errors."""
    from apps.audit.services import record as audit
    headers, rows = parse_upload(upload)
    allowed = ("name", "domain") + COMPANY_TARGETS[2:]
    if mapping in (None, ""):
        suggested = suggest_mapping(headers)
        rename = {"company_name": "name", "full_name": "name", "company_domain": "domain"}
        mapping = {h: rename.get(t, t) for h, t in suggested.items() if rename.get(t, t) in allowed}
    else:
        mapping = read_mapping(ws, headers, mapping, targets=allowed)
    items, errors = [], []
    for number, record in _records(headers, rows, mapping):
        try:
            if not (record.get("name") or companies.normalize_domain(record.get("domain")
                                                                    or record.get("website_url"))):
                raise Invalid("missing", fields={"name": ["A name or domain is required."]})
            companies.clean_data(record)
            items.append({k: v for k, v in record.items() if v})
        except Invalid as exc:
            errors += _field_errors(number, exc)
    with transaction.atomic():
        _, created = companies.bulk_ensure(ws, items, provider="csv_import")
        audit(ws, user, "company.imported", None, {"created": created, "rows": len(items)})
    return {"created": created, "matched": len(items) - created, "rejected_rows": len({e["row"] for e in errors}),
            "errors": errors[:200], "mapping": mapping}


def erase_rows(ws, email):
    """DSAR: drop the person from stored previews."""
    removed = 0
    for prev in ImportPreview.objects.filter(workspace_id=ws.id, status="preview"):
        keep = [r for r in prev.valid_rows if r["data"].get("email", "").lower() != email]
        if len(keep) != len(prev.valid_rows):
            removed += len(prev.valid_rows) - len(keep)
            prev.valid_rows = keep
            prev.save(update_fields=["valid_rows"])
    return removed


def purge_expired(ws):
    return ImportPreview.objects.filter(workspace_id=ws.id, status="preview",
                                        expires_at__lt=timezone.now()).update(status="expired", valid_rows=[])
