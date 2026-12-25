"""Pure rule-based fit scoring (FR-ICP-04, FR-ICP-07). No database access, so research scripts can reuse it."""
import re

from . import lexicon

DEFAULT_WEIGHTS = {"industries": 30, "employee_range": 20, "geographies": 15, "keywords": 20, "tech_stack": 10,
                   "revenue_bands": 5, "funding_stages": 5, "negative_keywords": 25}


def _has(text, term):
    return re.search(rf"(?<![a-z0-9]){re.escape(term.lower())}(?![a-z0-9])", text) is not None


def company_text(c):
    tech = c.get("attributes", {}).get("tech_stack") or []
    tech = tech if isinstance(tech, list) else [tech]
    return " ".join(str(v) for v in (c.get("name"), c.get("industry"), c.get("industry"), c.get("geography"),
                                     c.get("description"), " ".join(map(str, tech))) if v).lower()


def _industry(wanted, company, text):
    industry = (company.get("industry") or "").lower()
    for item in wanted:
        target = item.lower()
        if industry and (target in industry or industry in target):
            return 1.0, f"industry '{company['industry']}' matches '{item}'"
        terms = lexicon.INDUSTRIES.get(item, ("",))[0].split("|")
        if industry and any(t and _has(industry, t) for t in terms):
            return 1.0, f"industry '{company['industry']}' is part of '{item}'"
    for item in wanted:
        terms = lexicon.INDUSTRIES.get(item, ("",))[0].split("|") + [item.lower()]
        hit = next((t for t in terms if t and _has(text, t)), None)
        if hit:
            return 0.5, f"description mentions '{hit}'"
    return 0.0, f"industry '{company.get('industry') or 'unknown'}' is outside the target"


def _employees(low, high, count):
    if count is None:
        return 0.0, "employee count unknown"
    label = f"{low or 0}-{high or 'any'}"
    if count >= (low or 0) and (not high or count <= high):
        return 1.0, f"{count} employees is within {label}"
    if count >= (low or 0) * 0.5 and (not high or count <= high * 2):
        return 0.5, f"{count} employees is close to {label}"
    return 0.0, f"{count} employees is outside {label}"


def _geography(wanted, geography):
    place = (geography or "").strip().lower()
    if not place:
        return 0.0, "location unknown"
    for item in wanted:
        target = item.lower()
        if target in place or place in target or place in lexicon.REGIONS.get(target, ()):
            return 1.0, f"'{geography}' is within '{item}'"
    return 0.0, f"'{geography}' is outside the target locations"


def _overlap(wanted, text, full_at):
    hits = [w for w in wanted if _has(text, w)]
    share = min(len(hits) / max(min(len(wanted), full_at), 1), 1.0)
    return share, f"matched {', '.join(hits[:5])}" if hits else "no matching terms"


def score_company(attributes, weights, company):
    """Returns (score 0-100, contributions). Only attributes the ICP specifies are counted."""
    weights = {**DEFAULT_WEIGHTS, **(weights or {})}
    text = company_text(company)
    extra = company.get("attributes") or {}
    parts = []
    if attributes.get("industries"):
        parts.append(("industries", *_industry(attributes["industries"], company, text)))
    low, high = attributes.get("employee_min"), attributes.get("employee_max")
    if low or high:
        parts.append(("employee_range", *_employees(low, high, company.get("employee_count"))))
    if attributes.get("geographies"):
        parts.append(("geographies", *_geography(attributes["geographies"], company.get("geography"))))
    if attributes.get("keywords"):
        parts.append(("keywords", *_overlap(attributes["keywords"], text, 4)))
    if attributes.get("tech_stack"):
        parts.append(("tech_stack", *_overlap(attributes["tech_stack"], text, 2)))
    for key, source in (("revenue_bands", company.get("revenue_band")), ("funding_stages", extra.get("funding_stage"))):
        if attributes.get(key):
            hit = str(source or "").lower() in [v.lower() for v in attributes[key]]
            parts.append((key, 1.0 if hit else 0.0, f"{source or 'unknown'}"))
    total = sum(weights[name] for name, _, _ in parts)
    contributions = [{"attribute": name, "weight": weights[name], "match": round(match, 3),
                      "points": round(100 * weights[name] * match / total, 2) if total else 0.0, "detail": detail}
                     for name, match, detail in parts]
    score = sum(c["points"] for c in contributions)
    negatives = [w for w in attributes.get("negative_keywords") or [] if _has(text, w)]
    if negatives:
        penalty = -float(weights["negative_keywords"])
        contributions.append({"attribute": "negative_keywords", "weight": weights["negative_keywords"], "match": 1.0,
                              "points": penalty, "detail": f"contains {', '.join(negatives[:5])}"})
        score += penalty
    return round(min(max(score, 0.0), 100.0), 2), contributions


def icp_text(attributes, extra=""):
    words = []
    for key in ("industries", "geographies", "job_titles", "keywords", "tech_stack"):
        words += attributes.get(key) or []
    words += attributes.get("industries") or []
    return f"{' '.join(words)} {extra}".lower().strip()
