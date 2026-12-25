"""Workspace data export (blueprint 18.2): every module's records as JSON files in one ZIP.

Credentials, tokens, key hashes, signing secrets and SMTP settings are never part of it: each module lists
the fields it exports.
"""
import json
import tempfile
import zipfile
from importlib import import_module

from django.core.serializers.json import DjangoJSONEncoder
from django.utils import timezone

from . import services

MODULES = ("companies", "contacts", "leads", "lists", "icp", "campaigns", "sending", "inbox", "crm",
           "compliance", "channels", "mailboxes", "deliverability", "enrichment", "strategist", "integrations",
           "billing", "audit", "ai_gateway")
FORMAT_VERSION = 1


def _write(archive, name, records):
    """Stream one JSON array into the archive; returns the number of records."""
    count = 0
    with archive.open(name, "w", force_zip64=True) as out:
        out.write(b"[")
        for record in records:
            out.write(b",\n" if count else b"\n")
            out.write(json.dumps(record, cls=DjangoJSONEncoder, ensure_ascii=False).encode())
            count += 1
        out.write(b"\n]\n")
    return count


def build(ws):
    """Returns (open file positioned at 0, {table: record count})."""
    target = tempfile.SpooledTemporaryFile(max_size=10_000_000)
    counts = {}
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        settings = {f: getattr(ws, f) for f in (
            "id", "name", "slug", "workspace_type", "company_website", "timezone", "default_send_window",
            "postal_address", "sender_identity", "retention_days", "status", "created_at")}
        counts["workspace"] = _write(archive, "workspace.json", [settings])
        counts["members"] = _write(archive, "members.json", services.member_directory(ws.id))
        for module in MODULES:
            for name, queryset in import_module(f"apps.{module}.services").export_tables(ws).items():
                counts[name] = _write(archive, f"{name}.json", queryset.iterator(chunk_size=500))
        archive.writestr("manifest.json", json.dumps({
            "format_version": FORMAT_VERSION, "workspace_id": str(ws.id),
            "exported_at": timezone.now().isoformat(), "records": counts,
            "not_included": "Passwords, API keys, tokens, webhook secrets and addresses, and mailbox or "
                            "provider credentials."}, indent=2))
    target.seek(0)
    return target, counts
