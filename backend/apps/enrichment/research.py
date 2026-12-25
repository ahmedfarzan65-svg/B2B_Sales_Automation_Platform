"""Reproducible experiments on synthetic fixtures (RQ1 ICP ranking, RQ2 enrichment order; NFR-DEP-02).

Everything here is pure and seeded: the same seed gives byte-identical results. Nothing is real data.
"""
import math
import random
from decimal import Decimal

from apps.icp.services import embedding_similarity, score_company

from . import ordering, providers

ICP_ATTRIBUTES = {
    "industries": ["Software", "Financial Services"], "employee_min": 50, "employee_max": 500,
    "geographies": ["United States", "Europe"], "keywords": ["payments", "compliance", "api"],
    "tech_stack": ["aws", "salesforce"], "negative_keywords": ["student project"],
}
_DESCRIPTIONS = {
    "Software": ["cloud api platform for developers", "saas workflow automation for teams"],
    "Financial Services": ["payments and compliance infrastructure for banks", "digital lending with a public api"],
    "Healthcare": ["clinic scheduling for patients", "medical records for hospitals"],
    "Manufacturing": ["industrial machinery fabrication", "factory production line parts"],
    "Hospitality": ["boutique hotel and restaurant group", "travel bookings for tourists"],
}


def candidates(n, seed):
    """Synthetic companies with a graded expert-style label (0-3) derived from hidden ground truth."""
    rng = random.Random(seed)
    rows = []
    for i in range(n):
        industry = rng.choice(list(_DESCRIPTIONS))
        employees = rng.choice([8, 30, 70, 140, 320, 480, 900, 4000])
        geography = rng.choice(["United States", "Germany", "France", "Brazil", "Japan", "Pakistan"])
        tech = rng.sample(["aws", "salesforce", "sap", "azure", "shopify"], 2)
        label = int(industry in ICP_ATTRIBUTES["industries"]) + int(50 <= employees <= 500) \
            + int(geography in ("United States", "Germany", "France"))
        if rng.random() < 0.15:  # label noise: experts disagree with firmographics sometimes
            label = max(0, min(3, label + rng.choice([-1, 1])))
        rows.append({"id": i, "name": f"Synthetic {i}", "industry": industry, "employee_count": employees,
                     "geography": geography, "revenue_band": "",
                     "description": rng.choice(_DESCRIPTIONS[industry]), "attributes": {"tech_stack": tech},
                     "label": label})
    return rows


def precision_at_k(labels, k, threshold=2):
    top = labels[:k]
    return sum(1 for x in top if x >= threshold) / len(top) if top else 0.0


def ndcg_at_k(labels, k):
    def dcg(values):
        return sum((2 ** v - 1) / math.log2(i + 2) for i, v in enumerate(values[:k]))
    ideal = dcg(sorted(labels, reverse=True))
    return dcg(labels) / ideal if ideal else 0.0


def evaluate_ranking(n=200, seed=7, ks=(5, 10, 25)):
    rows = candidates(n, seed)
    rng = random.Random(seed + 1)
    methods = {
        "rules": {r["id"]: score_company(ICP_ATTRIBUTES, {}, r)[0] for r in rows},
        "embedding": dict(zip((r["id"] for r in rows), embedding_similarity(ICP_ATTRIBUTES, rows))),
        "random": {r["id"]: rng.random() for r in rows},
    }
    out = {}
    for name, scores in methods.items():
        labels = [r["label"] for r in sorted(rows, key=lambda r: (-scores[r["id"]], r["id"]))]
        out[name] = {**{f"precision@{k}": round(precision_at_k(labels, k), 4) for k in ks},
                     **{f"ndcg@{k}": round(ndcg_at_k(labels, k), 4) for k in ks}}
    return out


# True (hidden) behaviour of the synthetic providers for one field.
TRUE_HIT = {"apollo": 0.55, "hunter": 0.65, "pdl": 0.70}
TRUE_VERIFIED = {"apollo": 0.85, "hunter": 0.90, "pdl": 0.80}


def evaluate_enrichment(n=2000, seed=7, budget=None, warmup=200):
    """Waterfall for a verified email. The learned order updates its statistics as it goes."""
    names, fields, out = list(TRUE_HIT), ["verified_email"], {}
    truth = random.Random(seed)
    world = [{p: (truth.random() < TRUE_HIT[p], truth.random() < TRUE_VERIFIED[p]) for p in names}
             for _ in range(n)]
    for mode in ordering.MODES:
        stats, cost, verified, calls = {}, Decimal(0), 0, 0
        order = ["pdl", "apollo", "hunter"]  # the fixed baseline
        for record, answers in enumerate(world):
            if mode == "hit_rate_per_cost" and record % warmup == 0 and record:
                order = ordering.base_order(names, mode, fields, stats, providers.PRICES, providers.SUPPORTS)
            for name in ordering.order_for(record, mode, order, seed):
                price = providers.PRICES[name]
                if budget is not None and cost + price > Decimal(str(budget)):
                    break
                cost += price
                calls += 1
                found, good = answers[name]
                attempts, hits = stats.get((name, "verified_email"), (0, 0))
                stats[(name, "verified_email")] = (attempts + 1, hits + int(found))
                if found and good:
                    verified += 1
                    break
        out[mode] = {"records": n, "lookups": calls, "cost_usd": float(cost), "verified_emails": verified,
                     "coverage": round(verified / n, 4),
                     "cost_per_verified_email": round(float(cost) / verified, 5) if verified else None}
    return out
