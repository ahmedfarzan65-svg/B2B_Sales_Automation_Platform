"""ChannelService: consent, SMS and channel activity (FR-CHN-01..08).

LinkedIn and call steps only ever create CRM tasks; nothing here automates those networks.
"""
import base64
import hashlib
import hmac
import logging
import re
from datetime import timedelta

import requests
from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from shared.db import workspace_context
from shared.errors import Invalid, NotFound, RuleFailed
from shared.windows import next_in_window

from .models import CHANNELS, ContactChannelConsent, SMSMessage

log = logging.getLogger("worker")
QUIET_WINDOW = {"days": [0, 1, 2, 3, 4, 5, 6], "start": "09:00", "end": "20:00"}
E164 = re.compile(r"^\+[1-9]\d{6,14}$")
STOP_WORDS = {"stop", "stopall", "unsubscribe", "cancel", "end", "quit", "optout", "opt-out", "revoke"}
START_WORDS = {"start", "unstop"}
HELP_WORDS = {"help", "info"}


def consent_status(ws_id, contact_id, channel):
    return (ContactChannelConsent.objects.filter(workspace_id=ws_id, contact_id=contact_id, channel=channel)
            .values_list("consent_status", flat=True).first())


def has_consent(ws_id, contact_id, channel):
    return consent_status(ws_id, contact_id, channel) == "granted"


def consents(ws, contact_id):
    rows = {c.channel: c for c in ContactChannelConsent.objects.filter(workspace_id=ws.id, contact_id=contact_id)}
    return [{"channel": c, "status": rows[c].consent_status if c in rows else "unknown",
             "source": rows[c].source if c in rows else "",
             "captured_at": rows[c].captured_at if c in rows else None,
             "revoked_at": rows[c].revoked_at if c in rows else None} for c in CHANNELS]


CONSENT_ORDERING = ("captured_at", "-captured_at", "channel", "-channel")


def consent_list(ws, filters=None):
    """Every recorded consent decision in the workspace, newest first (FR-CHN-01, FR-CMP-05)."""
    f = filters or {}
    qs = ContactChannelConsent.objects.filter(workspace_id=ws.id).select_related("contact")
    if f.get("channel"):
        qs = qs.filter(channel=f["channel"])
    if f.get("status"):
        qs = qs.filter(consent_status=f["status"])
    for word in str(f.get("q") or "").split()[:5]:
        qs = qs.filter(Q(contact__email__icontains=word) | Q(contact__first_name__icontains=word)
                       | Q(contact__last_name__icontains=word) | Q(source__icontains=word))
    ordering = f.get("ordering")
    return qs.order_by(ordering if ordering in CONSENT_ORDERING else "-captured_at", "id")


@transaction.atomic
def set_consent(ws, contact, channel, status, source, actor=None):
    """FR-CHN-01/03, audited (FR-CMP-09)."""
    from apps.audit.services import record
    if channel not in CHANNELS or status not in ("granted", "denied", "revoked"):
        raise Invalid("Unknown channel or consent status.")
    if status == "granted" and not str(source).strip():
        raise Invalid("Record where this consent came from.")
    row, _ = ContactChannelConsent.objects.update_or_create(
        workspace_id=ws.id, contact=contact, channel=channel,
        defaults={"consent_status": status, "source": str(source)[:200], "captured_at": timezone.now(),
                  "revoked_at": None if status == "granted" else timezone.now()})
    record(ws, actor, "consent.changed", row, {"channel": channel, "status": status, "source": str(source)[:200]})
    return row


# SMS --------------------------------------------------------------------------

def queue_sms(ws, contact, body, *, key):
    """Idempotent. Delivery and every safety check happen in the worker."""
    row, _ = SMSMessage.objects.get_or_create(
        workspace_id=ws.id, idempotency_key=key[:160],
        defaults={"contact": contact, "body": body[:1600], "direction": "out"})
    return row


def _credential(ws):
    from apps.enrichment.services import get_credential
    found = get_credential(ws, "twilio")
    return found if found else (None, {})


def sms_block_reason(ws, contact):
    """FR-CHN-02: SMS is sent only with recorded consent."""
    from apps.compliance.services import suppression_reason
    from apps.platform_admin.services import kill_switch_active
    if kill_switch_active():
        return "kill_switch"
    if ws.status != "active":
        return "workspace_inactive"
    if not ws.sender_identity.strip():
        return "missing_sender_identity"
    if not E164.match(contact.phone or ""):
        return "no_phone"
    if not has_consent(ws.id, contact.id, "sms"):
        return "no_sms_consent"
    reason = suppression_reason(ws.id, contact.email) if contact.email else None
    if reason and reason.endswith(("dsar", "domain_blocked")):
        return reason
    return None


def _compose(ws, body):
    text = body
    if ws.sender_identity.lower() not in text.lower():
        text = f"{ws.sender_identity}: {text}"
    if "stop" not in text.lower():
        text = f"{text}\nReply STOP to opt out."
    return text[:1600]


def twilio_send(secret, config, to, body):
    res = requests.post(
        f"https://api.twilio.com/2010-04-01/Accounts/{config['account_sid']}/Messages.json",
        data={"To": to, "From": config.get("from_number", ""), "Body": body},
        auth=(config["account_sid"], secret), timeout=20, allow_redirects=False)
    if res.status_code >= 500:
        raise RuntimeError("twilio_unavailable")
    if res.status_code >= 400:
        return None, f"twilio_{res.status_code}"
    return res.json().get("sid", ""), ""


def _claim(ws_id, sms_id, now):
    from apps.contacts.services import get as get_contact
    from apps.tenancy.services import get_workspace
    with workspace_context(ws_id):
        sms = (SMSMessage.objects.select_for_update(skip_locked=True)
               .filter(id=sms_id, status="queued", send_after__lte=now).first())
        if sms is None:
            return None
        ws = get_workspace(ws_id)
        contact = get_contact(ws, sms.contact_id)
        reason = "contact_missing" if contact is None else sms_block_reason(ws, contact)
        if reason in ("kill_switch", "workspace_inactive"):
            sms.send_after, sms.block_reason = now + timedelta(minutes=5), reason
        elif reason:
            sms.status, sms.block_reason = "blocked", reason[:80]
        elif next_in_window(now, QUIET_WINDOW, ws.timezone) != now:  # quiet hours
            sms.send_after, sms.block_reason = next_in_window(now, QUIET_WINDOW, ws.timezone), "quiet_hours"
        else:
            sms.status, sms.locked_at, sms.block_reason = "sending", now, ""
        sms.save(update_fields=["status", "send_after", "block_reason", "locked_at"])
        if sms.status != "sending":
            return None
        secret, config = _credential(ws)
        return sms, contact.phone, _compose(ws, sms.body), secret, config


def deliver(ws_id, sms_id, now=None):
    claimed = _claim(ws_id, sms_id, now or timezone.now())
    if claimed is None:
        return None
    sms, phone, text, secret, config = claimed
    status, sid, reason = "sent", f"sandbox-{sms.id.hex}", ""
    if secret and config.get("account_sid") and settings.EMAIL_LIVE_SENDING:
        try:
            sid, reason = twilio_send(secret, config, phone, text)
            status, sid = ("failed", "") if reason else ("sent", sid)
        except Exception as exc:  # may have been accepted: never resend
            status, sid, reason = "uncertain", "", type(exc).__name__
    with workspace_context(ws_id):
        SMSMessage.objects.filter(id=sms.id, status__in=("sending", "uncertain")).update(
            status=status, provider_sid=sid[:80], block_reason=reason[:80])
        if status == "sent":
            from apps.audit.services import record
            from apps.crm.services import log_activity
            record(ws_id, None, "sms.sent", sms, {"contact_id": str(sms.contact_id)})
            log_activity(ws_id, "contact", sms.contact_id, "sms.sent", "SMS sent", {"sms_id": str(sms.id)})
    return status


def run_due(ws_id, now=None):
    moment = now or timezone.now()
    with workspace_context(ws_id):
        SMSMessage.objects.filter(workspace_id=ws_id, status="sending",
                                  locked_at__lt=moment - timedelta(minutes=10)).update(
            status="uncertain", block_reason="worker_lost")
        ids = list(SMSMessage.objects.filter(workspace_id=ws_id, status="queued", send_after__lte=moment)
                   .order_by("send_after").values_list("id", flat=True)[:100])
    sent = 0
    for sms_id in ids:
        try:
            sent += deliver(ws_id, sms_id, now) == "sent"
        except Exception:
            log.exception("sms %s failed", sms_id)
    return sent


def valid_twilio_signature(token, url, params, signature):
    data = url + "".join(f"{k}{params[k]}" for k in sorted(params))
    expected = base64.b64encode(hmac.new(token.encode(), data.encode(), hashlib.sha1).digest()).decode()
    return hmac.compare_digest(expected, signature or "")


def handle_inbound(ws, from_phone, body, sid=""):
    """FR-CHN-03: STOP takes effect immediately for every contact with that number."""
    from apps.contacts.services import search
    word = (body or "").strip().lower().strip(".!")
    matches = search(ws, {}).filter(phone=from_phone)[:20] if from_phone else []
    for contact in matches:
        if sid and SMSMessage.objects.filter(workspace_id=ws.id, idempotency_key=f"in:{sid}:{contact.id}").exists():
            continue
        SMSMessage.objects.create(workspace_id=ws.id, contact=contact, direction="in", body=(body or "")[:1600],
                                  status="received", provider_sid=sid[:80],
                                  idempotency_key=f"in:{sid or timezone.now().timestamp()}:{contact.id}"[:160])
        if word in STOP_WORDS:
            set_consent(ws, contact, "sms", "revoked", "SMS STOP reply")
            SMSMessage.objects.filter(workspace_id=ws.id, contact=contact, status="queued").update(
                status="blocked", block_reason="no_sms_consent")
        elif word in START_WORDS:
            set_consent(ws, contact, "sms", "granted", "SMS START reply")
    if word in HELP_WORDS:
        return f"{ws.sender_identity}: reply STOP to opt out. {ws.postal_address}".strip()
    return ""


def activity_log(ws, contact_id):
    """FR-CHN-07: what happened per channel, newest first."""
    from apps.sending.services import jobs
    rows = [{"channel": "email", "direction": "out", "status": j.status, "summary": j.subject,
             "at": j.sent_at or j.scheduled_at} for j in jobs(ws).filter(contact_id=contact_id)[:200]]
    rows += [{"channel": "sms", "direction": s.direction, "status": s.status, "summary": s.body[:160],
              "at": s.created_at}
             for s in SMSMessage.objects.filter(workspace_id=ws.id, contact_id=contact_id).order_by("-created_at")[:200]]
    return sorted(rows, key=lambda r: r["at"], reverse=True)


def sms_for_contact(ws, contact_id):
    return [{"direction": s.direction, "body": s.body, "status": s.status, "at": s.created_at.isoformat()}
            for s in SMSMessage.objects.filter(workspace_id=ws.id, contact_id=contact_id).order_by("created_at")]


def erase(ws, contact_id):
    return SMSMessage.objects.filter(workspace_id=ws.id, contact_id=contact_id).delete()[0]


def purge(ws, before):
    return SMSMessage.objects.filter(workspace_id=ws.id, created_at__lt=before).delete()[0]


def require_contact(ws, contact_id):
    from apps.contacts.services import get
    contact = get(ws, contact_id)
    if contact is None:
        raise NotFound()
    return contact


def send_now(ws, contact, body, key):
    reason = sms_block_reason(ws, contact)
    if reason:
        raise RuleFailed(f"SMS cannot be sent: {reason.replace('_', ' ')}.", code=reason)
    return queue_sms(ws, contact, body, key=key)


def export_tables(ws):
    """This module's part of the workspace data export (no secrets)."""
    from shared.export import rows

    from . import models as m
    return {
        "channel_consents": rows(m.ContactChannelConsent, ws, "contact channel consent_status source captured_at revoked_at"),
        "sms_messages": rows(m.SMSMessage, ws, "contact direction body status block_reason"),
    }
