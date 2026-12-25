"""DeliverabilityService / HealthMonitor (FR-DLV-01..06, FR-SND-10, FR-MBX-08)."""
from datetime import timedelta
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from shared import cache
from shared.errors import Invalid

from . import blocklist
from .models import DeliverabilityPolicy, HealthSnapshot

WINDOW = timedelta(days=7)
HARD_COMPLAINT_LIMIT = Decimal("0.003")  # bulk-sender ceiling: thresholds must stay below it


def policy(ws):
    row = DeliverabilityPolicy.objects.filter(workspace_id=ws.id).first()
    return row or DeliverabilityPolicy(workspace_id=ws.id, max_complaint_rate=Decimal("0.001"),
                                       max_bounce_rate=Decimal("0.05"), min_health_score=Decimal(60), min_sample=20)


@transaction.atomic
def update_policy(ws, actor, data, request=None):
    from apps.audit.services import record
    if "max_complaint_rate" in data and not 0 < data["max_complaint_rate"] < HARD_COMPLAINT_LIMIT:
        raise Invalid("The complaint threshold must be above 0 and below 0.30%.")
    row, _ = DeliverabilityPolicy.objects.get_or_create(workspace_id=ws.id)
    for key, value in data.items():
        setattr(row, key, value)
    row.save()
    record(ws, actor, "deliverability.policy_updated", row, {k: str(v) for k, v in data.items()}, request)
    return row


def check_blocklist(ws, row, actor=None, request=None, resolve=None):
    """Look a sending domain up on DNS blocklists; tell the team when it becomes listed."""
    from apps.audit.services import record
    from apps.mailboxes.services import save_blocklist
    from apps.tenancy.services import notify
    before = {r["zone"] for r in (row.blocklist or {}).get("results", []) if r["status"] == "listed"}
    result = blocklist.check(row.domain, resolve)
    listed = {r["zone"] for r in result["results"] if r["status"] == "listed"}
    # A lookup that fails must not make an old listing look new next time.
    unsure = {r["zone"] for r in result["results"] if r["status"] == "unknown"}
    for old in (row.blocklist or {}).get("results", []):
        if old["status"] == "listed" and old["zone"] in unsure - listed:
            result["results"] = [r for r in result["results"] if r["zone"] != old["zone"]] + [{**old, "stale": True}]
            result["status"] = "listed"
    save_blocklist(row, result)
    if listed - before:
        notify(ws.id, "deliverability", f"{row.domain} is on a blocklist",
               f"Listed by {', '.join(sorted(listed))}. Pause sending from this domain and ask the list to remove it.",
               f"/app/w/{ws.id}/deliverability")
    if actor is not None:
        record(ws, actor, "domain.blocklist_checked", row, {"status": result["status"]}, request)
    return row


def monitor_blocklists(ws, resolve=None, now=None):
    """Once a day per domain."""
    from apps.mailboxes.services import domains_due_for_blocklist
    rows = domains_due_for_blocklist(ws, (now or timezone.now()) - timedelta(hours=24))
    for row in rows:
        check_blocklist(ws, row, resolve=resolve)
    return len(rows)


def score_for(sent, bounced, complaints, replies):
    """100 minus penalties for bounces and complaints, small credit for replies."""
    if not sent:
        return Decimal(100)
    value = 100 - (bounced / sent) * 500 - (complaints / sent) * 10000 + min(replies / sent * 50, 5)
    return Decimal(str(round(max(0, min(100, value)), 2)))


def _window_metrics(ws, mailbox=None, campaign_id=None, since=None):
    from apps.sending.services import metrics
    start = timezone.now() - WINDOW
    if since and since > start:
        start = since
    return metrics(ws, mailbox_id=mailbox.id if mailbox else None, campaign_id=campaign_id, since=start)


def breach(rules, sent, bounced, complaints):
    """The pause reason, or None. Rates only count once the sample is large enough (two complaints always do)."""
    if not sent:
        return None
    if complaints and complaints / sent >= float(rules.max_complaint_rate) and (
            sent >= rules.min_sample or complaints >= 2):
        return f"Complaint rate {complaints / sent:.2%} reached the {float(rules.max_complaint_rate):.2%} limit."
    if sent >= rules.min_sample and bounced / sent >= float(rules.max_bounce_rate):
        return f"Bounce rate {bounced / sent:.1%} reached the {float(rules.max_bounce_rate):.1%} limit."
    return None


def evaluate(ws, mailbox):
    """Recompute a mailbox's health after a delivery signal; pause or throttle it when needed."""
    from apps.mailboxes import services as mailboxes
    from apps.tenancy.services import notify
    rules = policy(ws)
    m = _window_metrics(ws, mailbox, since=mailbox.health_reset_at)
    sent, bounced, complaints = m["sent"], m["bounced"], m["complaints"]
    enough = sent >= rules.min_sample
    score = score_for(sent, bounced, complaints, m["replied"]) if enough or complaints else Decimal(100)
    rising = enough and bounced / sent >= float(rules.max_bounce_rate) / 2
    mailboxes.set_health(mailbox, score, Decimal("0.50") if rising else Decimal("1.00"))
    reason = breach(rules, sent, bounced, complaints)
    if reason is None and enough and score < rules.min_health_score:
        reason = f"Health score {score} is below the minimum of {rules.min_health_score}."
    if reason and mailbox.status == "active":
        mailboxes.pause(ws, mailbox, reason)
        notify(ws.id, "deliverability", f"Mailbox {mailbox.email} was paused", reason,
               f"/app/w/{ws.id}/deliverability")
    return score


def evaluate_campaign(ws, campaign_id):
    """FR-SND-10: pause a campaign whose own bounce or complaint rate breaches the thresholds."""
    from apps.campaigns.services import pause
    m = _window_metrics(ws, campaign_id=campaign_id)
    reason = breach(policy(ws), m["sent"], m["bounced"], m["complaints"])
    if reason:
        pause(ws, campaign_id, reason, None)
    return reason


def snapshot(ws, mailbox):
    m = _window_metrics(ws, mailbox)
    return HealthSnapshot.objects.create(
        workspace_id=ws.id, mailbox=mailbox, score=mailbox.health_score, sent=m["sent"], bounced=m["bounced"],
        complaints=m["complaints"], replies=m["replied"])


def mailbox_health(ws, mailbox):
    from apps.mailboxes.services import domain_authenticated, effective_cap, warmup_cap

    def build():
        m = _window_metrics(ws, mailbox)
        sent = m["sent"] or 0
        history = HealthSnapshot.objects.filter(workspace_id=ws.id, mailbox=mailbox).order_by("-created_at")[:48]
        advice = []
        if domain_authenticated(ws, mailbox.email) is not True:
            advice.append("Check SPF, DKIM and DMARC for this domain.")
        if mailbox.status == "paused":
            advice.append("Fix the cause, clean the audience, then resume the mailbox.")
        if mailbox.throttle_factor < 1:
            advice.append("Sending is slowed because bounces are rising. Verify addresses before sending more.")
        return {
            "mailbox_id": str(mailbox.id), "email": mailbox.email, "status": mailbox.status,
            "pause_reason": mailbox.pause_reason, "health_score": float(mailbox.health_score),
            "throttle_factor": float(mailbox.throttle_factor), "daily_limit": mailbox.daily_limit,
            "warmup_cap": warmup_cap(mailbox), "todays_cap": effective_cap(mailbox),
            "window_days": WINDOW.days, "sent": sent, "bounced": m["bounced"], "complaints": m["complaints"],
            "replies": m["replied"], "bounce_rate": round(m["bounced"] / sent, 5) if sent else 0,
            "complaint_rate": round(m["complaints"] / sent, 5) if sent else 0,
            "reply_rate": round(m["replied"] / sent, 5) if sent else 0, "advice": advice,
            "history": [{"at": h.created_at.isoformat(), "score": float(h.score), "sent": h.sent,
                         "bounced": h.bounced, "complaints": h.complaints, "replies": h.replies}
                        for h in reversed(list(history))],
        }

    return cache.remember(ws.id, "deliverability", f"mailbox:{mailbox.id}:{mailbox.status}", 30, build)


def export_tables(ws):
    """This module's part of the workspace data export (no secrets)."""
    from shared.export import rows

    from . import models as m
    return {
        "mailbox_health": rows(m.HealthSnapshot, ws, "mailbox score sent bounced complaints replies"),
    }
