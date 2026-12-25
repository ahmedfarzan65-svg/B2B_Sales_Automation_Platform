"""Dashboards, funnel, breakdowns, CSV export and the weekly summary (FR-ANA-01..06).

Aggregates are cached per workspace for a short time and invalidated by domain events (NFR-PERF-02).
"""
import csv
import io
from datetime import timedelta
from zoneinfo import ZoneInfo

from django.utils import timezone

from shared.cache import remember
from shared.csvsafe import cell
from shared.errors import Invalid
from shared.mail import send_system

from .stats import fisher_two_sided

TTL = 60
MIN_PER_VARIANT = 30
ALPHA = 0.05
DIMENSIONS = ("mailbox", "template", "campaign", "variant", "icp", "provider")
REPORTS = ("campaigns", "funnel", "breakdowns", "daily")
WIDGETS = {
    "ribbon": "Pipeline ribbon", "campaign_metrics": "Campaign results", "daily_activity": "Daily sending",
    "funnel": "Funnel", "pipeline": "Deal forecast", "tasks": "My tasks", "usage": "Plan usage",
    "deliverability": "Mailbox health", "inbox": "Replies to review",
}
SIZES = ("small", "medium", "large")
DEFAULT_LAYOUT = [{"id": key, "size": "large" if key == "ribbon" else "medium", "hidden": False}
                  for key in WIDGETS]


def _rate(part, whole):
    return round(part * 100 / whole, 1) if whole else 0.0


def overview(ws):
    """Live counts for the pipeline ribbon: ICP, leads, verified, contacted, replied, deals."""
    def build():
        from apps.crm import services as crm
        from apps.icp import services as icps
        from apps.inbox import services as inbox
        from apps.leads import services as leads

        status = leads.status_counts(ws)
        return {"ribbon": [
            {"key": "icps", "label": "ICPs", "count": len(icps.list_icps(ws))},
            {"key": "leads", "label": "Leads", "count": sum(status.values())},
            {"key": "verified", "label": "Verified", "count": leads.verified_count(ws)},
            {"key": "contacted", "label": "Contacted",
             "count": sum(status.get(s, 0) for s in ("contacted", "replied", "won", "lost"))},
            {"key": "replied", "label": "Replied", "count": status.get("replied", 0) + status.get("won", 0)},
            {"key": "deals", "label": "Deals", "count": crm.deal_count(ws)}],
            "unread_replies": inbox.unread_count(ws), "replies_to_review": inbox.review_count(ws),
            "generated_at": timezone.now().isoformat()}
    return remember(ws.id, "analytics", "overview", TTL, build)


def campaigns(ws, days=30):
    """FR-ANA-01."""
    def build():
        from apps.campaigns import services as campaign_service
        from apps.sending import services as sending

        since = timezone.now() - timedelta(days=days)
        totals = sending.metrics(ws, since=since)
        sent = totals.get("sent", 0)
        rows = [{**c, "reply_rate": _rate(c.get("replied", 0), c.get("sent", 0)),
                 "bounce_rate": _rate(c.get("bounced", 0), c.get("sent", 0))}
                for c in campaign_service.list_summaries(ws)]
        return {"days": days, "totals": totals,
                "rates": {k: _rate(totals.get(k, 0), sent)
                          for k in ("delivered", "opened", "clicked", "replied", "bounced", "unsubscribed",
                                    "complaints")},
                "campaigns": rows, "daily": sending.daily_series(ws, days=days)}
    return remember(ws.id, "analytics", f"campaigns:{days}", TTL, build)


def funnel(ws):
    """FR-ANA-02: each stage counts leads that reached it at least once, with step conversion."""
    def build():
        from apps.crm import services as crm
        from apps.leads import services as leads

        status = leads.status_counts(ws)
        replied = status.get("replied", 0) + status.get("won", 0)
        steps = [("leads", "Leads", sum(status.values())),
                 ("contacted", "Contacted", replied + status.get("contacted", 0) + status.get("lost", 0)),
                 ("replied", "Replied", replied),
                 ("deals", "Deals", leads.count_in_deals(ws, crm.contact_ids_on_deals(ws))),
                 ("won", "Won", status.get("won", 0))]
        out, previous = [], None
        for key, label, count in steps:
            out.append({"key": key, "label": label, "count": count,
                        # A deal can be opened for someone who never replied; a share above 100% would mean nothing.
                        "conversion": None if previous is None or count > previous else _rate(count, previous)})
            previous = count
        return {"stages": out, "lost": status.get("lost", 0), "suppressed": status.get("suppressed", 0)}
    return remember(ws.id, "analytics", "funnel", TTL, build)


def breakdown(ws, by):
    """FR-ANA-03: by mailbox, template, campaign, variant, ICP or enrichment provider."""
    if by not in DIMENSIONS:
        raise Invalid(f"Break down by one of: {', '.join(DIMENSIONS)}.")

    def build():
        if by == "icp":
            from apps.crm.scoring import icp_breakdown
            rows = icp_breakdown(ws)
        elif by == "provider":
            from apps.enrichment import services as enrichment
            found = enrichment.stats(ws).get("by_provider", [])
            if isinstance(found, dict):
                found = [{"provider": k, **(v if isinstance(v, dict) else {"value": v})} for k, v in found.items()]
            rows = [{"key": r.get("provider", ""), "label": r.get("provider", ""), **r} for r in found]
        else:
            from apps.sending import services as sending
            rows = [{**r, "reply_rate": _rate(r.get("replied", 0), r.get("sent", 0)),
                     "bounce_rate": _rate(r.get("bounced", 0), r.get("sent", 0))}
                    for r in sending.breakdown(ws, by)]
        return {"by": by, "rows": rows}
    return remember(ws.id, "analytics", f"breakdown:{by}", TTL, build)


def experiments(ws):
    """A/B reply-rate comparison for every campaign step that has two or more variants."""
    def build():
        from apps.sending import services as sending

        steps = {}
        for row in sending.variant_results(ws):
            key = row["variant"].split(":")[0]
            if not 0 < len(key) <= 3:  # only A/B keys; "manual" and friends are template labels
                continue
            step = steps.setdefault((str(row["campaign_id"]), row["node_id"]),
                                    {"campaign": row["campaign__name"], "variants": {}})
            totals = step["variants"].setdefault(key, [0, 0])
            totals[0] += row["n_sent"]
            totals[1] += row["n_replied"]
        out = []
        for (campaign_id, node_id), step in steps.items():
            found = sorted(step["variants"].items())
            if len(found) < 2:
                continue
            best_key, (best_sent, best_replied) = max(found, key=lambda v: v[1][1] / v[1][0] if v[1][0] else 0)
            alpha = ALPHA / (len(found) * (len(found) - 1) / 2)  # Bonferroni over all pairs
            comparisons = []
            for key, (sent, replied) in found:
                if key == best_key:
                    continue
                enough = min(sent, best_sent) >= MIN_PER_VARIANT
                p = fisher_two_sided(best_replied, best_sent, replied, sent) if enough else None
                comparisons.append({"variant": key, "p_value": None if p is None else round(p, 4),
                                    "verdict": "not_enough_data" if p is None else
                                    "significant" if p < alpha else "not_significant"})
            verdicts = {c["verdict"] for c in comparisons}
            out.append({"campaign_id": campaign_id, "campaign": step["campaign"], "node_id": node_id,
                        "leader": best_key, "alpha": round(alpha, 4),
                        "conclusive": verdicts == {"significant"},
                        "variants": [{"variant": k, "sent": s, "replied": r, "reply_rate": _rate(r, s)}
                                     for k, (s, r) in found],
                        "comparisons": comparisons})
        return {"min_per_variant": MIN_PER_VARIANT, "tests": sorted(out, key=lambda t: (t["campaign"], t["node_id"]))}
    return remember(ws.id, "analytics", "experiments", TTL, build)


def unit_costs(ws, days=30, other_cost=0):
    """Cost per lead, reply and meeting request from the data and AI spend recorded in the period."""
    from apps.ai_gateway.services import cost_since
    from apps.billing.services import used_since
    from apps.inbox.services import meeting_requests_since
    from apps.leads.services import created_since
    from apps.sending.services import replies_since

    since = timezone.now() - timedelta(days=days)
    enrichment = float(used_since(ws, "enrichment_usd", since))
    ai = float(cost_since(ws, since))
    total = round(enrichment + ai + float(other_cost), 4)
    counts = {"lead": created_since(ws, since), "reply": replies_since(ws, since),
              "meeting": meeting_requests_since(ws, since)}
    return {"days": days, "currency": "USD",
            "costs": {"enrichment": round(enrichment, 4), "ai": round(ai, 4), "other": float(other_cost),
                      "total": total},
            "counts": counts,
            "per": {k: round(total / n, 4) if n else None for k, n in counts.items()},
            "notes": ["Enrichment is the spend recorded in the usage ledger. Sandbox providers record simulated "
                      "prices, not money paid.",
                      "AI cost is estimated from token counts at list prices.",
                      "A meeting means a conversation where the reply asked for a meeting, not a held meeting.",
                      "Subscription, mailbox and staff costs are only included if you enter them."]}


def export_csv(ws, report, by="mailbox", days=30):
    """FR-ANA-05. Every cell is neutralised against spreadsheet formula injection."""
    if report == "campaigns":
        rows = campaigns(ws, days)["campaigns"]
    elif report == "daily":
        rows = campaigns(ws, days)["daily"]
    elif report == "funnel":
        rows = funnel(ws)["stages"]
    elif report == "breakdowns":
        rows = breakdown(ws, by)["rows"]
    else:
        raise Invalid(f"Report must be one of: {', '.join(REPORTS)}.")
    out = io.StringIO()
    if rows:
        columns = list(dict.fromkeys(k for row in rows for k in row))
        writer = csv.writer(out)
        writer.writerow([cell(c) for c in columns])
        writer.writerows([[cell(row.get(c)) for c in columns] for row in rows])
    return out.getvalue()


# ---- dashboard layout (FR-ANA-04) ------------------------------------------------------------------
def layout(ws, user):
    from .models import DashboardLayout
    row = DashboardLayout.objects.filter(workspace_id=ws.id, user=user).first()
    saved = [w for w in row.widgets if w.get("id") in WIDGETS] if row else []
    known = {w["id"] for w in saved}
    return saved + [w for w in DEFAULT_LAYOUT if w["id"] not in known]


def save_layout(ws, user, widgets):
    from .models import DashboardLayout
    ids = [w["id"] for w in widgets]
    if len(ids) != len(set(ids)) or set(ids) - set(WIDGETS):
        raise Invalid("Each widget must be a known widget, listed once.")
    DashboardLayout.objects.update_or_create(workspace_id=ws.id, user=user,
                                             defaults={"widgets": [dict(w) for w in widgets]})
    return layout(ws, user)


# ---- weekly summary (FR-ANA-06) --------------------------------------------------------------------
def send_weekly_summary(ws, now=None):
    """Monday from 08:00 in the workspace timezone, once per ISO week, to owners and admins."""
    from django.contrib.auth import get_user_model

    from apps.audit.services import query, record
    from apps.platform_admin.services import feature_enabled
    from apps.tenancy.services import member_ids

    local = (now or timezone.now()).astimezone(ZoneInfo(ws.timezone or "UTC"))
    if local.weekday() != 0 or local.hour < 8 or not feature_enabled(ws, "weekly_summary"):
        return 0
    week = "{0}-W{1:02d}".format(*local.isocalendar()[:2])
    if query(ws, "analytics.weekly_summary").filter(metadata__week=week).exists():
        return 0
    data = campaigns(ws, 7)
    totals = data["totals"]
    if not totals.get("sent"):
        return 0
    steps = "\n".join(f"  {s['label']}: {s['count']}" for s in funnel(ws)["stages"])
    body = (f"Week {week} for {ws.name}\n\nSent: {totals.get('sent', 0)}\nReplied: {totals.get('replied', 0)} "
            f"({data['rates']['replied']}%)\nBounced: {totals.get('bounced', 0)}\nUnsubscribed: "
            f"{totals.get('unsubscribed', 0)}\n\nFunnel\n{steps}\n")
    emails = list(get_user_model().objects.filter(id__in=member_ids(ws.id, "members.manage"), is_active=True)
                  .values_list("email", flat=True))
    for email in emails:
        send_system(f"Weekly summary: {ws.name}", body, email)
    record(ws, None, "analytics.weekly_summary", metadata={"week": week, "recipients": len(emails)})
    return len(emails)
