"""Lead score comparison baselines (FR-CRM-08, research question RQ3).

The live score (ICP fit + engagement) is owned by the leads module. This module measures how well it ranks
leads that actually converted, against simpler baselines, so the choice can be defended with numbers.
"""
import random

CONVERTED = ("replied", "won")
METHODS = {
    "combined": ("Fit and engagement (live score)", lambda r: r["score"]),
    "fit_only": ("ICP fit only", lambda r: r["fit_score"]),
    "engagement_only": ("Engagement only", lambda r: r["engagement_score"]),
    "recency": ("Newest first", lambda r: r["created_at"]),
    "random": ("Random order", None),
}


def evaluate(rows, k=None):
    """rows: dicts with score, fit_score, engagement_score, created_at, status."""
    total = len(rows)
    positives = sum(r["status"] in CONVERTED for r in rows)
    k = min(k or max(total // 10, 10), total)
    base = positives / total if total else 0
    out = []
    for key, (label, getter) in METHODS.items():
        if getter is None:
            ranked = sorted(rows, key=lambda r: str(r.get("id", "")))
            random.Random(42).shuffle(ranked)
        else:
            ranked = sorted(rows, key=getter, reverse=True)
        hits = sum(r["status"] in CONVERTED for r in ranked[:k])
        precision = hits / k if k else 0
        out.append({"method": key, "label": label, "precision_at_k": round(precision, 4),
                    "lift": round(precision / base, 2) if base else None,
                    "auc": _auc(rows, getter) if getter else 0.5})
    return {"leads": total, "converted": positives, "k": k, "methods": out,
            "enough_data": total >= 20 and positives >= 3}


def _auc(rows, getter):
    """Mann-Whitney AUC with tied ranks averaged."""
    ordered = sorted(rows, key=getter)
    rank_sum, positives, i = 0.0, 0, 0
    while i < len(ordered):
        j = i
        while j + 1 < len(ordered) and getter(ordered[j + 1]) == getter(ordered[i]):
            j += 1
        rank = (i + j) / 2 + 1
        for row in ordered[i:j + 1]:
            if row["status"] in CONVERTED:
                rank_sum += rank
                positives += 1
        i = j + 1
    negatives = len(ordered) - positives
    if not positives or not negatives:
        return None
    return round((rank_sum - positives * (positives + 1) / 2) / (positives * negatives), 4)


def lead_rows(ws, limit=20000):
    """Read-only projection of this workspace's leads."""
    from apps.leads import services as leads
    return list(leads.search(ws, {}).values("id", "score", "fit_score", "engagement_score", "created_at",
                                            "status")[:limit])


def icp_breakdown(ws):
    """Leads, replies and wins per ICP version (FR-ANA-03)."""
    from django.db.models import Count, Q
    from apps.icp import services as icps
    from apps.leads import services as leads

    rows = (leads.filter_queryset(ws, {}).order_by().values("icp_version_id")
            .annotate(n=Count("id"), replied=Count("id", filter=Q(status__in=CONVERTED)),
                      won=Count("id", filter=Q(status="won"))).order_by("-n")[:50])
    out = []
    for row in rows:
        version = icps.get_version(ws, row["icp_version_id"]) if row["icp_version_id"] else None
        profile = getattr(version, "icp", None)
        label = "No ICP" if profile is None else f"{profile.name} v{version.version_no}"
        out.append({"key": str(row["icp_version_id"] or "none"), "label": label, "leads": row["n"],
                    "replied": row["replied"], "won": row["won"]})
    return out
