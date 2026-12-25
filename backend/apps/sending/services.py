"""SendingService: durable, idempotent, gated email delivery.

FR-SND-01..09, FR-CMP-01/02/04/09, NFR-REL-01/02, NFR-PERF-03.

Delivery protocol for one job (`process_job`):
  tx 1  lock the row (skip_locked), run every gate, mark it `sending`, reserve the plan quota  -> COMMIT
  net   hand the message to the transport (no database transaction is open)
  tx 2  record the outcome
A crash between tx 1 and tx 2 leaves the job `sending`; `recover_stale` turns it into `uncertain`,
which is never re-sent automatically.
"""
import hashlib
import logging
import random
import uuid
from datetime import timedelta
from zoneinfo import ZoneInfo

from django.conf import settings
from django.core.cache import cache as cache_backend
from django.db import connection, transaction
from django.db.models import Count, Q
from django.db.models.functions import TruncDate
from django.utils import timezone

from shared import cache, outbox
from shared.db import workspace_context
from shared.windows import DEFAULT

from . import compose
from .models import DeliveryEvent, SendAttempt, SendJob, SuppressionDecision
from .schedule import jittered, next_allowed, plan_slots  # noqa: F401  (re-exported)

log = logging.getLogger("worker")

MAX_ATTEMPTS = 5
STALE_AFTER = timedelta(minutes=10)
NEW_ACCOUNT_DAYS, NEW_ACCOUNT_DAILY_CAP = 14, 100  # FR-CMP-08
IN_FLIGHT = ("sending", "sent", "uncertain")
REPLY_NODE = "reply"
GDPR_PLACES = {
    "at", "be", "bg", "hr", "cy", "cz", "dk", "ee", "fi", "fr", "de", "gr", "hu", "ie", "it", "lv", "lt", "lu", "mt",
    "nl", "pl", "pt", "ro", "sk", "si", "es", "se", "is", "li", "no", "gb", "uk", "austria", "belgium", "bulgaria",
    "croatia", "cyprus", "czechia", "denmark", "estonia", "finland", "france", "germany", "greece", "hungary",
    "ireland", "italy", "latvia", "lithuania", "luxembourg", "malta", "netherlands", "poland", "portugal", "romania",
    "slovakia", "slovenia", "spain", "sweden", "iceland", "norway", "united kingdom", "europe", "eu",
}


def is_gdpr_place(geography):
    parts = [p.strip().lower() for p in str(geography or "").split(",") if p.strip()]
    return any(p in GDPR_PLACES for p in parts)


# Creating jobs ---------------------------------------------------------------

def new_message_id(mailbox_email):
    return f"<{uuid.uuid4().hex}@{mailbox_email.rpartition('@')[2]}>"


def schedule_job(ws, *, mailbox, contact, to_email, subject, body, key, scheduled_at=None, campaign=None,
                 enrollment=None, template=None, node_id="", variant="", in_reply_to=""):
    """Idempotent per key: a retried caller gets the original job back (FR-SND-02)."""
    return SendJob.objects.get_or_create(
        workspace_id=ws.id, idempotency_key=key[:160],
        defaults={"mailbox": mailbox, "contact": contact, "to_email": to_email.strip().lower(),
                  "subject": compose.one_line(subject)[:300], "body": body, "campaign": campaign,
                  "enrollment": enrollment, "template": template, "node_id": node_id, "variant": variant[:20],
                  "in_reply_to": in_reply_to[:200], "message_id": new_message_id(mailbox.email),
                  "scheduled_at": scheduled_at or timezone.now()})


def cancel_pending(ws, *, contact_id=None, email=None, campaign_id=None, reason="cancelled", keep_replies=True):
    qs = SendJob.objects.filter(workspace_id=ws.id, status="pending")
    if contact_id:
        qs = qs.filter(contact_id=contact_id)
    if email:
        qs = qs.filter(to_email=email.strip().lower())
    if campaign_id:
        qs = qs.filter(campaign_id=campaign_id)
    if keep_replies:
        qs = qs.exclude(node_id=REPLY_NODE)
    return qs.update(status="cancelled", block_reason=reason[:80])


def postpone_pending(ws, contact_id, until, reason):
    return SendJob.objects.filter(workspace_id=ws.id, contact_id=contact_id, status="pending",
                                  scheduled_at__lt=until).update(scheduled_at=until, block_reason=reason[:80])


# Eligibility -------------------------------------------------------------------

def recipient_reason(ws, contact, *, email=None, campaign=None, now=None):
    """Permanent reasons why this person must not be emailed; None when eligible.

    Used by dry runs, scheduling and, again, immediately before each send.
    """
    from apps.channels.services import consent_status
    from apps.compliance.services import suppression_reason
    from apps.contacts.services import merge_fields
    if contact is None:
        return "contact_missing"
    email = (email or contact.email or "").strip().lower()
    if not email:
        return "no_email"
    if (contact.email or "").strip().lower() != email:
        return "recipient_changed"
    reason = suppression_reason(ws.id, email)
    if reason:
        return reason
    if consent_status(ws.id, contact.id, "email") in ("denied", "revoked"):
        return "consent_revoked"
    if campaign is not None:
        if contact.email_status == "invalid":
            return "email_invalid"
        if not contact.lawful_basis and is_gdpr_place(merge_fields(contact).get("geography")):
            return "missing_lawful_basis"
        if campaign.audience_list_id and campaign.audience_list.flagged_purchased:
            return "purchased_list"
        if campaign.cooldown_days:
            since = (now or timezone.now()) - timedelta(days=campaign.cooldown_days)
            if (SendJob.objects.filter(workspace_id=ws.id, to_email=email, status__in=IN_FLIGHT, locked_at__gte=since)
                    .exclude(campaign_id=campaign.id).exclude(campaign=None).exists()):
                return "cooldown"
    return None


class Decision:
    def __init__(self, action, reason="", when=None):
        self.action, self.reason, self.when = action, reason, when  # allow | defer | block | cancel


def _local_day_start(now, tz_name):
    return now.astimezone(ZoneInfo(tz_name or "UTC")).replace(hour=0, minute=0, second=0, microsecond=0)


def _windows(job, ws):
    windows = [(job.mailbox.sending_window or ws.default_send_window or DEFAULT, ws.timezone)]
    if job.campaign and job.campaign.send_window:
        windows.append((job.campaign.send_window, job.campaign.timezone))
    return windows


def _next_day(job, ws, now):
    tomorrow = _local_day_start(now, ws.timezone) + timedelta(days=1)
    return jittered(tomorrow, _windows(job, ws))


def sent_today(ws, now, mailbox_id=None):
    qs = SendJob.objects.filter(workspace_id=ws.id, status__in=IN_FLIGHT,
                                locked_at__gte=_local_day_start(now, ws.timezone))
    return (qs.filter(mailbox_id=mailbox_id) if mailbox_id else qs).count()


CAP_MARGIN, CAP_CACHE_SECONDS = 1000, 10


def _plan_allows(ws):
    """The month's ledger is only re-summed every few seconds while far from the cap, and on every send
    once close to it, so 100,000 sends a day do not re-aggregate the ledger 100,000 times."""
    from apps.billing.services import remaining
    key = f"ws:{ws.id}:email-headroom"
    headroom = cache_backend.get(key)
    if headroom is None or headroom < CAP_MARGIN:
        headroom = int(remaining(ws, "emails"))
        cache_backend.set(key, headroom, CAP_CACHE_SECONDS)
    # Jobs already in flight hold a reservation until their usage is recorded.
    return headroom - (SendJob.objects.filter(workspace_id=ws.id, status="sending").count()
                       if headroom < CAP_MARGIN else 0) >= 1


def gate(ws, job, now):
    """Every safety condition, evaluated immediately before the send (FR-SND-04, E.6)."""
    from apps.contacts.services import get as get_contact
    from apps.deliverability.services import policy
    from apps.mailboxes.services import effective_cap
    from apps.platform_admin.services import kill_switch_active

    def later(reason, minutes):
        return Decision("defer", reason, now + timedelta(minutes=minutes))

    reply = job.node_id == REPLY_NODE
    campaign, mailbox = job.campaign, job.mailbox
    if kill_switch_active():
        return later("kill_switch", 5)
    if ws.status != "active":
        return later("workspace_inactive", 60)
    if not reply:
        if campaign is None:
            return Decision("cancel", "campaign_removed")
        if campaign.status in ("paused", "draft", "scheduled"):
            return later("campaign_not_running", 5)
        if campaign.status != "running":
            return Decision("cancel", "campaign_closed")
        if job.enrollment is None or job.enrollment.status not in ("active", "waiting"):
            return Decision("cancel", "enrollment_stopped")
    if not ws.sender_identity.strip():
        return later("missing_sender_identity", 60)
    if not ws.postal_address.strip():
        return later("missing_postal_address", 60)
    if mailbox.status != "active":
        return later("mailbox_inactive", 15)
    if mailbox.health_score < policy(ws).min_health_score:
        return later("mailbox_unhealthy", 60)

    contact = get_contact(ws, job.contact_id) if job.contact_id else None
    if reply and contact is None:  # answering someone who wrote to us but is not a contact record
        from apps.compliance.services import suppression_reason
        reason = suppression_reason(ws.id, job.to_email)
    elif reply and (contact.email or "").strip().lower() != job.to_email:
        from apps.compliance.services import suppression_reason
        reason = suppression_reason(ws.id, job.to_email)
    else:
        reason = recipient_reason(ws, contact, email=job.to_email, campaign=None if reply else campaign, now=now)
    if reason:
        return Decision("block", reason)
    if "{{" in job.subject or "{{" in job.body or "}}" in job.subject or "}}" in job.body:
        return Decision("block", "unfilled_merge_field")

    if not reply:
        windows = _windows(job, ws)
        if next_allowed(now, windows) != now:
            return Decision("defer", "outside_window", jittered(now, windows))
        if sent_today(ws, now, mailbox.id) >= effective_cap(mailbox, now):
            return Decision("defer", "mailbox_daily_cap", _next_day(job, ws, now))
        if ws.created_at > now - timedelta(days=NEW_ACCOUNT_DAYS) and sent_today(ws, now) >= NEW_ACCOUNT_DAILY_CAP:
            return Decision("defer", "new_account_cap", _next_day(job, ws, now))
    if not _plan_allows(ws):
        return later("plan_cap", 360)
    return Decision("allow")


# Delivery ------------------------------------------------------------------------

def _advisory_lock(key):
    with connection.cursor() as cur:
        cur.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", [key])


def _job_done(ws, job):
    if job.enrollment_id:
        from apps.campaigns.services import on_job_done
        on_job_done(ws, job)


def claim(ws_id, job_id, now):
    """Transaction 1. Returns (ws, job, message, secret) when the job is committed as `sending`."""
    from apps.billing.services import lock_meter
    from apps.mailboxes.services import secret_for
    from apps.mailboxes.transports import NotSent
    from apps.tenancy.services import get_workspace
    with workspace_context(ws_id):
        job = (SendJob.objects.select_for_update(skip_locked=True, of=("self",))
               .select_related("campaign", "mailbox", "enrollment")
               .filter(id=job_id, workspace_id=ws_id, status="pending", scheduled_at__lte=now).first())
        if job is None:
            return None
        ws = get_workspace(ws_id)
        if ws is None:
            return None
        lock_meter(ws, "emails")  # serialises cap checks between concurrent workers
        decision = gate(ws, job, now)
        secret = None
        if decision.action == "allow":
            try:
                secret = secret_for(job.mailbox)
            except NotSent as exc:
                decision = Decision("defer", exc.code, now + timedelta(minutes=30))
        if decision.action == "defer":
            job.scheduled_at, job.block_reason = decision.when, decision.reason
            job.save(update_fields=["scheduled_at", "block_reason"])
            return None
        if decision.action != "allow":
            job.status = "blocked" if decision.action == "block" else "cancelled"
            job.block_reason = decision.reason
            job.save(update_fields=["status", "block_reason"])
            SuppressionDecision.objects.create(workspace_id=ws_id, send_job=job, allowed=False, reason=decision.reason)
            _job_done(ws, job)
            return None
        job.status, job.locked_at, job.attempts, job.block_reason = "sending", now, job.attempts + 1, ""
        job.save(update_fields=["status", "locked_at", "attempts", "block_reason"])
        SuppressionDecision.objects.create(workspace_id=ws_id, send_job=job, allowed=True)
        message = compose.build(ws, job, job.mailbox)
    return ws, job, message, secret


def _attempt(job, result, provider_id="", error=""):
    SendAttempt.objects.update_or_create(
        workspace_id=job.workspace_id, send_job=job, attempt_no=job.attempts,
        defaults={"result": result, "provider_message_id": provider_id[:200], "error_code": error[:200]})


def _finish_sent(ws, job, provider_id):
    from apps.audit.services import record
    from apps.leads import services as leads
    job.status, job.sent_at, job.block_reason = "sent", timezone.now(), ""
    job.save(update_fields=["status", "sent_at", "block_reason"])
    _count_usage(ws, job)
    _attempt(job, "sent", provider_id)
    record(ws, None, "email.sent", job, {"to": job.to_email, "mailbox": str(job.mailbox_id),
                                         "campaign": str(job.campaign_id or ""), "variant": job.variant})
    if job.node_id == REPLY_NODE:
        from apps.inbox.services import record_outbound
        record_outbound(ws, job)
    if job.contact_id:
        lead = leads.for_contact(ws, job.contact_id)
        if lead is not None and lead.status == "new":
            leads.set_status(ws, lead, "contacted")
        _timeline(ws.id, job.contact_id, "email.sent", f"Email sent: {job.subject}", {"send_job_id": str(job.id)})
    _job_done(ws, job)


def _timeline(ws_id, contact_id, activity, summary, payload):
    from apps.crm.services import log_activity
    log_activity(ws_id, "contact", contact_id, activity, summary[:200], payload)


def _count_usage(ws, job):
    from apps.billing.services import record_usage
    record_usage(ws, "emails", 1, "send_job", job.id, key=f"send:{job.id}")


def _finish_failed(ws, job, error):
    _attempt(job, "failed", error=error.code)
    if error.retryable and job.attempts < MAX_ATTEMPTS:
        job.status, job.locked_at, job.block_reason = "pending", None, error.code[:80]
        job.scheduled_at = timezone.now() + timedelta(seconds=60 * 2 ** job.attempts + random.uniform(0, 30))
        job.save(update_fields=["status", "locked_at", "scheduled_at", "block_reason"])
        return
    job.status, job.block_reason = "failed", error.code[:80]
    job.save(update_fields=["status", "block_reason"])
    if not error.bounce:  # a bounce is a recipient problem and is reported by deliverability
        from apps.platform_admin.services import alert
        alert(ws.id, "sending", f"Sends from mailbox {job.mailbox_id} are failing ({error.code[:80]}).")
    if error.bounce:
        record_event(ws, job, "hard_bounce", {"code": error.code})
    _job_done(ws, job)


def _finish_uncertain(ws, job, error):
    from apps.platform_admin.services import alert
    job.status, job.block_reason = "uncertain", "delivery_unknown"
    job.save(update_fields=["status", "block_reason"])
    _count_usage(ws, job)  # it may well have been delivered
    _attempt(job, "uncertain", error=error)
    alert(ws.id, "sending", f"Send {job.id} has an unknown outcome and will not be retried automatically.")
    _job_done(ws, job)


def process_job(ws_id, job_id, now=None):
    """Deliver one due job. Returns its final status, or None when nothing was attempted."""
    from apps.mailboxes.transports import NotSent, transport_for
    claimed = claim(ws_id, job_id, now or timezone.now())
    if claimed is None:
        return None
    ws, job, message, secret = claimed
    provider_id, failure, unknown = "", None, ""
    try:
        provider_id = transport_for(job.mailbox, job.to_email).send(job.mailbox, secret, message, job.to_email)
    except NotSent as exc:
        failure = exc
    except Exception as exc:  # the server may already have the message: never retry
        log.warning("send %s outcome unknown: %s", job.id, type(exc).__name__)
        unknown = type(exc).__name__
    with workspace_context(ws_id):
        job = (SendJob.objects.select_for_update(of=("self",)).select_related("campaign", "mailbox", "enrollment")
               .get(id=job.id))
        if job.status not in ("sending", "uncertain"):
            return job.status
        if failure is not None:
            _finish_failed(ws, job, failure)
        elif unknown:
            _finish_uncertain(ws, job, unknown)
        else:
            _finish_sent(ws, job, str(provider_id))
    return job.status


def recover_stale(ws, now=None):
    """NFR-REL-02: a job left `sending` by a dead worker is surfaced for review, never re-sent."""
    cutoff = (now or timezone.now()) - STALE_AFTER
    stale = list(SendJob.objects.select_for_update(skip_locked=True, of=("self",))
                 .select_related("campaign", "mailbox", "enrollment")
                 .filter(workspace_id=ws.id, status="sending", locked_at__lt=cutoff)[:500])
    for job in stale:
        _finish_uncertain(ws, job, "worker_lost")
    return len(stale)


def due_ids(ws_id, now, limit):
    return list(SendJob.objects.filter(workspace_id=ws_id, status="pending", scheduled_at__lte=now)
                .order_by("scheduled_at").values_list("id", flat=True)[:limit])


def run_due(ws_id, now=None, limit=500):
    """Worker entry point. Must run outside any transaction so that claims are durable before I/O."""
    from apps.tenancy.services import get_workspace
    if connection.in_atomic_block and not settings.TESTING:
        raise RuntimeError("run_due must not run inside a transaction")
    moment = now or timezone.now()
    with workspace_context(ws_id):
        recover_stale(get_workspace(ws_id), moment)
        ids = due_ids(ws_id, moment, limit)
    sent = 0
    for job_id in ids:
        try:
            sent += process_job(ws_id, job_id, now) == "sent"
        except Exception:  # one bad job must not stall the queue; BaseException (shutdown) propagates
            log.exception("send job %s failed", job_id)
    return sent


# Events and reporting -----------------------------------------------------------

EVENT_KINDS = ("delivered", "soft_bounce", "hard_bounce", "complaint", "open", "click", "reply", "unsubscribe")
_ONCE = ("open", "click", "hard_bounce", "complaint", "unsubscribe", "delivered")


def record_event(ws, job, kind, detail=None):
    """Append a delivery event and apply its consequences (FR-SND-06/07). Returns False for duplicates."""
    assert kind in EVENT_KINDS
    _advisory_lock(f"event:{job.id}:{kind}")
    if kind in _ONCE and DeliveryEvent.objects.filter(workspace_id=ws.id, send_job=job, kind=kind).exists():
        return False
    DeliveryEvent.objects.create(workspace_id=ws.id, send_job=job, kind=kind, detail=detail or {})
    cache.invalidate(ws.id, "deliverability")
    if kind in ("hard_bounce", "complaint"):
        from apps.campaigns.services import stop_for_contact
        from apps.compliance.services import suppress
        suppress(ws, job.to_email, "bounce" if kind == "hard_bounce" else "complaint", source="delivery_event")
        if job.contact_id:
            stop_for_contact(ws, job.contact_id, "bounced" if kind == "hard_bounce" else "unsubscribed")
        if kind == "hard_bounce" and job.contact_id:
            outbox.emit(ws.id, "email.bounced", job, {"contact_id": str(job.contact_id), "hard": True})
    if kind in ("hard_bounce", "soft_bounce", "complaint", "reply"):
        from apps.deliverability.services import evaluate
        evaluate(ws, job.mailbox)
    if kind in ("open", "click") and job.contact_id:
        from apps.leads.services import add_engagement
        add_engagement(ws, job.contact_id, 2 if kind == "open" else 5)
    return True


def get_job(ws, job_id):
    return SendJob.objects.filter(workspace_id=ws.id, id=job_id).select_related("mailbox", "campaign").first()


def jobs(ws):
    return SendJob.objects.filter(workspace_id=ws.id).select_related("mailbox", "campaign").order_by("-scheduled_at")


def find_by_message_ids(ws, message_ids):
    ids = [m for m in message_ids if m][:50]
    if not ids:
        return None
    return (SendJob.objects.filter(workspace_id=ws.id, message_id__in=ids)
            .select_related("mailbox", "campaign").order_by("-scheduled_at").first())


def latest_to(ws, email, *, mailbox=None):
    qs = SendJob.objects.filter(workspace_id=ws.id, to_email=email.strip().lower(), status__in=IN_FLIGHT)
    if mailbox is not None:
        qs = qs.filter(mailbox=mailbox)
    return qs.select_related("mailbox", "campaign").order_by("-locked_at").first()


def events_for_enrollment(ws, enrollment_id):
    return set(DeliveryEvent.objects.filter(workspace_id=ws.id, send_job__enrollment_id=enrollment_id)
               .values_list("kind", flat=True))


_EVENT_FIELDS = {"opened": "open", "clicked": "click", "replied": "reply", "bounced": "hard_bounce",
                 "unsubscribed": "unsubscribe", "complaints": "complaint"}


def _aggregates():
    values = {"sent": Count("id", filter=Q(status="sent"), distinct=True)}
    for name, kind in _EVENT_FIELDS.items():
        values[name] = Count("id", filter=Q(events__kind=kind), distinct=True)
    return values


def metrics(ws, *, campaign_id=None, since=None, mailbox_id=None):
    qs = SendJob.objects.filter(workspace_id=ws.id)
    if campaign_id:
        qs = qs.filter(campaign_id=campaign_id)
    if mailbox_id:
        qs = qs.filter(mailbox_id=mailbox_id)
    if since:
        qs = qs.filter(Q(sent_at__gte=since) | Q(sent_at=None, created_at__gte=since))
    row = qs.aggregate(scheduled=Count("id", filter=Q(status__in=("pending", "sending")), distinct=True),
                       **_aggregates())
    row["delivered"] = max(row["sent"] - row["bounced"], 0)
    return row


def breakdown(ws, by):
    fields = {"mailbox": ("mailbox_id", "mailbox__email"), "template": ("template_id", "template__name"),
              "campaign": ("campaign_id", "campaign__name"), "variant": ("variant", "variant")}
    if by not in fields:
        from shared.errors import Invalid
        raise Invalid("Group by mailbox, template, campaign or variant.")
    key, label = fields[by]
    values = _aggregates()
    rows = (SendJob.objects.filter(workspace_id=ws.id, status="sent").order_by()
            .values(*dict.fromkeys((key, label)))
            .annotate(**{f"n_{k}": values[k] for k in ("sent", "replied", "bounced")}))
    return [{"key": str(r[key] or ""), "label": r[label] or "None", "sent": r["n_sent"],
             "replied": r["n_replied"], "bounced": r["n_bounced"]} for r in rows]


def variant_results(ws):
    """Sends and replies per A/B variant of each campaign email step."""
    values = _aggregates()
    return list(SendJob.objects.filter(workspace_id=ws.id, status="sent", campaign__isnull=False).order_by()
                .values("campaign_id", "campaign__name", "node_id", "variant")
                .annotate(n_sent=values["sent"], n_replied=values["replied"]))


def replies_since(ws, since):
    """Sent messages that drew a reply in the period."""
    return (DeliveryEvent.objects.filter(workspace_id=ws.id, kind="reply", created_at__gte=since)
            .values("send_job_id").distinct().count())


def daily_series(ws, days=30):
    days = max(1, min(int(days), 366))
    today = timezone.now().date()
    start = today - timedelta(days=days - 1)
    series = {start + timedelta(days=i): {"sent": 0, "replied": 0, "bounced": 0} for i in range(days)}
    sent = (SendJob.objects.filter(workspace_id=ws.id, sent_at__date__gte=start).order_by()
            .annotate(d=TruncDate("sent_at")).values("d").annotate(n=Count("id")))
    for row in sent:
        if row["d"] in series:
            series[row["d"]]["sent"] = row["n"]
    events = (DeliveryEvent.objects.filter(workspace_id=ws.id, kind__in=("reply", "hard_bounce"),
                                           created_at__date__gte=start).order_by()
              .annotate(d=TruncDate("created_at")).values("d", "kind").annotate(n=Count("send_job", distinct=True)))
    for row in events:
        if row["d"] in series:
            series[row["d"]]["replied" if row["kind"] == "reply" else "bounced"] = row["n"]
    return [{"date": d.isoformat(), **v} for d, v in series.items()]


def redact_contact(ws, contact_id=None, *, email=None, before=None):
    """Strip personal content but keep counts and audit rows (FR-CMP-06/07).

    Call before a contact is erased so append-only event rows are never cascade-deleted.
    """
    qs = SendJob.objects.filter(workspace_id=ws.id)
    match = Q()
    if contact_id:
        match |= Q(contact_id=contact_id)
    if email:
        match |= Q(to_email=email.strip().lower())
    if match:
        qs = qs.filter(match)
    elif before is None:
        return 0
    if before is not None:
        qs = qs.filter(created_at__lt=before).exclude(body="")
    total = 0
    for job_id, to_email in list(qs.values_list("id", "to_email")):
        digest = hashlib.sha256(to_email.encode()).hexdigest()[:16]
        SendJob.objects.filter(id=job_id, status="pending").update(status="cancelled", block_reason="data_removed")
        total += SendJob.objects.filter(id=job_id).update(
            to_email=f"{digest}@redacted.invalid", subject="(removed)", body="", contact=None, enrollment=None)
    return total


def export_tables(ws):
    """This module's part of the workspace data export (no secrets)."""
    from shared.export import rows

    from . import models as m
    return {
        "messages_sent": rows(m.SendJob, ws, "campaign enrollment mailbox contact template node_id variant to_email subject body message_id scheduled_at status block_reason sent_at"),
        "delivery_events": rows(m.DeliveryEvent, ws, "send_job kind detail"),
    }
