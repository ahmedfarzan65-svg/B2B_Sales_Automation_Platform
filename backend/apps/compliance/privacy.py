"""Data-subject requests and retention (FR-CMP-06/07). Kept apart from the send-time checks."""
import logging
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from .models import DataSubjectRequest
from .services import normalize, suppress

log = logging.getLogger("app")


def process(ws, email, kind, actor):
    from apps.audit.services import record
    from apps.channels import services as channels
    from apps.contacts import services as contacts
    from apps.inbox import services as inbox
    from apps.sending import services as sending
    email = normalize(email)
    with transaction.atomic():
        request = DataSubjectRequest.objects.create(workspace_id=ws.id, contact_email=email, kind=kind,
                                                    requested_by=actor)
        contact = contacts.get_by_email(ws, email)
        if kind == "export":
            data = contacts.export_data(ws, email)
            data["emails_sent"] = [
                {"subject": j.subject, "status": j.status, "at": j.sent_at.isoformat() if j.sent_at else None}
                for j in sending.jobs(ws).filter(to_email=email)]
            data["messages"] = inbox.export_messages(ws, email)
            data["sms"] = channels.sms_for_contact(ws, contact.id) if contact else []
            request.result = data
        else:
            suppress(ws, email, "dsar", source="privacy_request", actor=actor)  # before erasing anything
            sending.cancel_pending(ws, email=email, reason="data_removed", keep_replies=False)
            counts = {"conversations": inbox.erase(ws, email),
                      "sms": channels.erase(ws, contact.id) if contact else 0,
                      "sends_redacted": sending.redact_contact(ws, contact.id if contact else None, email=email)}
            counts["records"] = contacts.erase(ws, email, actor)
            request.result = counts
        request.status, request.completed_at = "completed", timezone.now()
        request.save(update_fields=["result", "status", "completed_at"])
        record(ws, actor, f"privacy.{kind}", request, {})
    return request


def apply_retention(ws):
    from apps.channels import services as channels
    from apps.contacts import services as contacts
    from apps.inbox import services as inbox
    from apps.sending import services as sending
    before = timezone.now() - timedelta(days=ws.retention_days)
    removed = inbox.purge(ws, before) + channels.purge(ws, before) + sending.redact_contact(ws, before=before)
    removed += contacts.purge_stale(ws, before)
    DataSubjectRequest.objects.filter(workspace_id=ws.id, created_at__lt=before).update(result=None)
    if removed:
        log.info("retention removed %s records for workspace %s", removed, ws.id)
    return removed
