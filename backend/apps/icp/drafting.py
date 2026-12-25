"""Deterministic ICP drafter used by the `local` model (FR-ICP-02). Every attribute carries its evidence."""
import re
from collections import Counter

from . import lexicon

# Phrases that introduce who the seller sells to: evidence found after them counts three times.
_AUDIENCE = re.compile(r"(?:\bfor\b|\bhelp(?:s|ing)?\b|built for|serving|serve|trusted by|designed for|"
                       r"used by|target(?:ing|s)?)\s+([^.;:!?]{0,80})")


def _find(text, term):
    return len(re.findall(rf"(?<![a-z0-9]){re.escape(term)}(?![a-z0-9])", text))


def _matches(text, audience, table):
    """table: {label: 'a|b|c'} -> [(label, weighted_count, [terms])] best first."""
    out = []
    for label, terms in table.items():
        found = {t: _find(text, t) + 2 * _find(audience, t) for t in terms.split("|")}
        found = {t: n for t, n in found.items() if n}
        if found:
            out.append((label, sum(found.values()), sorted(found, key=lambda t: (-found[t], t))[:4]))
    return sorted(out, key=lambda x: (-x[1], x[0]))


def keywords_from(text, limit=8):
    words = [w for w in re.findall(r"[a-z][a-z0-9+-]{2,}", text) if w not in lexicon.STOPWORDS]
    bigrams = Counter(f"{a} {b}" for a, b in zip(words, words[1:]) if a != b)
    chosen = [p for p, n in sorted(bigrams.items(), key=lambda x: (-x[1], x[0])) if n >= 2][:limit // 2]
    covered = {w for p in chosen for w in p.split()}
    for word, _ in sorted(Counter(words).items(), key=lambda x: (-x[1], x[0])):
        if len(chosen) >= limit:
            break
        if word not in covered:
            chosen.append(word)
    return chosen


def _note(text, confidence, sources):
    return {"text": text, "confidence": round(confidence, 2), "sources": sources}


def _quantile(values, q):
    values = sorted(values)
    return values[min(int(q * (len(values) - 1) + 0.5), len(values) - 1)]


def draft(*, website_text="", description="", seeds=(), source_urls=(), target_goal=""):
    """seeds: company dicts (industry, employee_count, geography, attributes)."""
    text = f"{website_text} {description} {target_goal}".lower()
    audience = " ".join(_AUDIENCE.findall(text))
    sources = list(source_urls) + (["description"] if description else [])
    attributes, rationale, warnings = {}, {}, []

    industries = _matches(text, audience, {k: v[0] for k, v in lexicon.INDUSTRIES.items()})
    industries = [i for i in industries if i[1] >= max(2, industries[0][1] * 0.34)][:3] if industries else []
    seed_industries = [s["industry"] for s in seeds if s.get("industry")]
    if seed_industries:
        attributes["industries"] = [i for i, _ in Counter(seed_industries).most_common(3)]
        rationale["industries"] = _note(
            f"Taken from {len(seed_industries)} seed accounts.", 0.9, ["seed_accounts"])
    elif industries:
        attributes["industries"] = [i[0] for i in industries]
        evidence = "; ".join(f"{label}: {', '.join(terms)} ({n} mentions)" for label, n, terms in industries)
        rationale["industries"] = _note(f"The text refers to these markets. {evidence}.",
                                        min(0.45 + industries[0][1] / 20, 0.9), sources)

    counts = [s["employee_count"] for s in seeds if s.get("employee_count")]
    sizes = _matches(text, audience, {k: k for k in lexicon.SIZES})
    if counts:
        low, high = _quantile(counts, 0.1), _quantile(counts, 0.9)
        attributes["employee_min"], attributes["employee_max"] = max(int(low * 0.7), 1), int(high * 1.3) + 1
        rationale["employee_range"] = _note(f"Seed accounts employ between {low} and {high} people.", 0.85,
                                            ["seed_accounts"])
    elif sizes:
        ranges = [lexicon.SIZES[label] for label, _, _ in sizes[:2]]
        attributes["employee_min"] = min(r[0] for r in ranges)
        attributes["employee_max"] = max(r[1] for r in ranges)
        rationale["employee_range"] = _note(
            f"Size wording found: {', '.join(t for _, _, terms in sizes[:2] for t in terms)}.", 0.65, sources)
    else:
        attributes["employee_min"], attributes["employee_max"] = 20, 500
        rationale["employee_range"] = _note(
            "No company size was stated, so this is a common B2B starting range. Please check it.", 0.2, [])

    geos = _matches(text, audience, lexicon.GEOGRAPHIES)
    seed_geos = [s["geography"] for s in seeds if s.get("geography")]
    if seed_geos:
        attributes["geographies"] = [g for g, _ in Counter(seed_geos).most_common(5)]
        rationale["geographies"] = _note("Locations of the seed accounts.", 0.85, ["seed_accounts"])
    elif geos:
        attributes["geographies"] = [g[0] for g in geos[:4]]
        rationale["geographies"] = _note(f"Places named: {', '.join(t for g in geos[:4] for t in g[2][:2])}.",
                                         0.6, sources)
    else:
        warnings.append("No target geography was found. Add one before scoring if location matters.")

    functions = _matches(text, audience, {v: k for k, v in lexicon.FUNCTIONS.items()})
    titles, why = [], []
    for label, _, terms in functions[:3]:
        titles += label.split("|")[:2]
        why.append(f"mentions {terms[0]}")
    for industry in attributes.get("industries", [])[:2]:
        if industry in lexicon.INDUSTRIES:
            titles += lexicon.INDUSTRIES[industry][1].split("|")[:2]
            why.append(f"typical {industry} buyers")
    if titles:
        attributes["job_titles"] = list(dict.fromkeys(titles))[:8]
        rationale["job_titles"] = _note(f"Likely buyers because the text {'; '.join(why)}.",
                                        0.7 if functions else 0.4, sources)
        lowered = [t.lower() for t in attributes["job_titles"]]
        attributes["seniorities"] = [level for level, cues in lexicon.SENIORITY.items()
                                     if any(c in t for t in lowered for c in cues)]
        rationale["seniorities"] = _note("Derived from the suggested job titles.", 0.5, [])

    seed_tech = [str(t) for s in seeds for t in (s.get("attributes", {}).get("tech_stack") or [])]
    tech = [t for t in lexicon.TECH if _find(text, t)]
    if seed_tech or tech:
        attributes["tech_stack"] = [t for t, _ in Counter(seed_tech).most_common(5)] or tech[:6]
        rationale["tech_stack"] = _note("Tools used by seed accounts." if seed_tech
                                        else "Tools named in the text.", 0.55,
                                        ["seed_accounts"] if seed_tech else sources)
    funding = [f[0] for f in _matches(text, audience, lexicon.FUNDING)]
    if funding:
        attributes["funding_stages"] = funding[:3]
        rationale["funding_stages"] = _note("Funding stages named in the text.", 0.5, sources)

    seed_text = " ".join(str(s.get("description") or "") for s in seeds).lower()
    keywords = keywords_from(f"{text} {seed_text}")
    if keywords:
        attributes["keywords"] = keywords
        rationale["keywords"] = _note("Most frequent meaningful terms in the source text.", 0.6, sources)
    attributes["negative_keywords"] = list(lexicon.DEFAULT_NEGATIVES)
    rationale["negative_keywords"] = _note("Default exclusions for accounts that are unlikely to buy.", 0.3, [])
    if "industries" not in attributes:
        warnings.append("No industry could be identified. Add at least one industry.")
    if len(text.split()) < 30 and not seeds:
        warnings.append("Very little source text was available, so confidence is low.")
    return {"attributes": attributes, "rationale": rationale, "warnings": warnings}
