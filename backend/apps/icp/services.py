"""ICPService and FitScoringService (FR-ICP-01..08; S1 version compare)."""
import hashlib
import logging
import re
from datetime import timedelta

from django.db import IntegrityError, transaction
from django.db.models import Max
from django.utils import timezone

from apps.companies import services as companies
from shared import cache, outbox
from shared.errors import APIError, Conflict, Invalid, NotFound, RuleFailed

from . import drafting, extraction, lexicon
from .embeddings import get_embedder
from .models import CompanyFitScore, ICP, ICPJob, ICPSeedAccount, ICPSource, ICPVersion
from .scoring import DEFAULT_WEIGHTS, company_text, icp_text, score_company

log = logging.getLogger("worker")

LIST_KEYS = ("industries", "geographies", "job_titles", "seniorities", "keywords", "negative_keywords",
             "revenue_bands", "tech_stack", "funding_stages")
NUMBER_KEYS = ("employee_min", "employee_max")
RATIONALE_KEYS = LIST_KEYS + ("employee_range",)
MAX_SCORED = 5000
MAX_PERSONAS = 5
FIRMOGRAPHIC = ("industries", "employee_range", "geographies", "revenue_bands")


# ---- validation ---------------------------------------------------------------------------------

def validate_attributes(value, *, strict=True):
    """Also used on model output, where unknown or malformed values are dropped (strict=False)."""
    if not isinstance(value, dict):
        raise Invalid("Attributes must be an object.", fields={"attributes": ["Invalid."]})
    out, errors = {}, {}
    for key, raw in value.items():
        if key in LIST_KEYS:
            if isinstance(raw, str):
                raw = [raw]
            if not isinstance(raw, list) or not all(isinstance(v, (str, int, float)) for v in raw):
                errors[key] = ["Give a list of text values."]
                continue
            items = list(dict.fromkeys(str(v).strip()[:80] for v in raw if str(v).strip()))[:30]
            if items:
                out[key] = items
        elif key in NUMBER_KEYS:
            if raw in (None, ""):
                continue
            try:
                number = int(raw)
                if not 0 <= number <= 10_000_000:
                    raise ValueError
            except (TypeError, ValueError, OverflowError):
                errors[key] = ["Give a whole number."]
                continue
            if number:
                out[key] = number
        else:
            errors[key] = ["Unknown attribute."]
    if out.get("employee_min") and out.get("employee_max") and out["employee_min"] > out["employee_max"]:
        if strict:
            errors["employee_max"] = ["Must be at least the minimum."]
        else:
            out["employee_min"], out["employee_max"] = out["employee_max"], out["employee_min"]
    if errors and strict:
        raise Invalid("Check the ICP attributes.", fields={f"attributes.{k}": v for k, v in errors.items()})
    return out


def validate_weights(value):
    if not value:
        return dict(DEFAULT_WEIGHTS)
    if not isinstance(value, dict):
        raise Invalid("Weights must be an object.")
    out = dict(DEFAULT_WEIGHTS)
    for key, raw in value.items():
        if key not in DEFAULT_WEIGHTS or not isinstance(raw, (int, float)) or not 0 <= raw <= 100:
            raise Invalid("Weights are numbers from 0 to 100 for known attributes.",
                          fields={f"weights.{key}": ["Invalid."]})
        out[key] = raw
    return out


def clean_rationale(value):
    out = {}
    for key, raw in (value or {}).items() if isinstance(value, dict) else []:
        if key not in RATIONALE_KEYS:
            continue
        raw = raw if isinstance(raw, dict) else {"text": raw}
        try:
            confidence = min(max(float(raw.get("confidence", 0.5)), 0), 1)
        except (TypeError, ValueError):
            confidence = 0.5
        sources = raw.get("sources") if isinstance(raw.get("sources"), list) else []
        out[key] = {"text": str(raw.get("text", ""))[:600], "confidence": round(confidence, 2),
                    "sources": [str(s)[:500] for s in sources[:6]]}
    return out


# ---- reads --------------------------------------------------------------------------------------

def get(ws, id):
    pk = companies.valid_uuid(id)
    return ICP.objects.filter(workspace_id=ws.id, id=pk).first() if pk else None


def require(ws, id):
    icp = get(ws, id)
    if icp is None:
        raise NotFound("That ICP was not found.")
    return icp


def get_version(ws, id):
    pk = companies.valid_uuid(id)
    return ICPVersion.objects.select_related("icp").filter(workspace_id=ws.id, id=pk).first() if pk else None


def require_version(ws, id):
    version = get_version(ws, id)
    if version is None:
        raise NotFound("That ICP version was not found.")
    return version


def current_version(ws, icp):
    return ICPVersion.objects.filter(workspace_id=ws.id, icp=icp, version_no=icp.current_version).first()


def list_icps(ws):
    def load():
        versions = {(v["icp_id"], v["version_no"]): v["id"] for v in
                    ICPVersion.objects.filter(workspace_id=ws.id).values("id", "icp_id", "version_no")}
        return [{"id": str(i.id), "name": i.name, "status": i.status,
                 "current_version_id": str(versions[(i.id, i.current_version)])
                 if (i.id, i.current_version) in versions else None}
                for i in ICP.objects.filter(workspace_id=ws.id).order_by("-created_at")]
    return cache.remember(ws.id, "icps", "list", 60, load)


# ---- writes -------------------------------------------------------------------------------------

def _audit(ws, actor, action, obj, metadata=None):
    from apps.audit.services import record
    record(ws, actor, action, obj, metadata)


@transaction.atomic
def create(ws, actor, *, name, source_type="manual", website_url="", description="", attributes=None,
           rationale=None, weights=None):
    icp = ICP.objects.create(workspace=ws, name=name[:140], source_type=source_type,
                             website_url=website_url[:200], description=description, created_by=actor)
    if attributes is not None:
        add_version(ws, icp, attributes, actor, rationale=rationale, weights=weights, model_name="manual")
    _audit(ws, actor, "icp.created", icp)
    cache.invalidate(ws.id, "icps")
    return icp


@transaction.atomic
def add_version(ws, icp, attributes, actor, *, rationale=None, weights=None, model_name="manual"):
    """Versions are immutable; every edit creates the next one."""
    attributes = validate_attributes(attributes)
    if not attributes:
        raise Invalid("An ICP needs at least one criterion.", fields={"attributes": ["Required."]})
    locked = ICP.objects.select_for_update().get(id=icp.id, workspace_id=ws.id)
    number = (ICPVersion.objects.filter(icp=locked).aggregate(n=Max("version_no"))["n"] or 0) + 1
    version = ICPVersion.objects.create(
        workspace=ws, icp=locked, version_no=number, attributes=attributes, rationale=clean_rationale(rationale),
        weights=validate_weights(weights), model_name=model_name[:80], created_by=actor)
    locked.current_version = icp.current_version = number
    locked.save(update_fields=["current_version"])
    _audit(ws, actor, "icp.version_saved", version, {"version_no": number})
    cache.invalidate(ws.id, "icps")
    return version


def update(ws, icp, actor, **changes):
    if changes.get("status") == "active" and not icp.current_version:
        raise RuleFailed("Save a version before activating this ICP.")
    for key, value in changes.items():
        setattr(icp, key, value)
    icp.save(update_fields=list(changes))
    _audit(ws, actor, "icp.updated", icp, {"fields": sorted(changes)})
    cache.invalidate(ws.id, "icps")
    return icp


def delete(ws, icp, actor):
    with transaction.atomic():
        _audit(ws, actor, "icp.deleted", icp, {"name": icp.name})
        icp.delete()
    cache.invalidate(ws.id, "icps")


def set_seeds(ws, icp, company_ids):
    found = companies.get_many(ws, company_ids)
    if len(found) != len(set(map(str, company_ids))):
        raise NotFound("One of the seed companies was not found.")
    ICPSeedAccount.objects.filter(workspace_id=ws.id, icp=icp).delete()
    ICPSeedAccount.objects.bulk_create([ICPSeedAccount(workspace=ws, icp=icp, company=c) for c in found])
    return found


def seed_companies(ws, icp):
    ids = ICPSeedAccount.objects.filter(workspace_id=ws.id, icp=icp).values_list("company_id", flat=True)
    return companies.get_many(ws, list(ids))


def compare(ws, icp, a, b):
    """S1: attribute-level difference between two versions (by version number)."""
    rows = {v.version_no: v for v in ICPVersion.objects.filter(workspace_id=ws.id, icp=icp, version_no__in=[a, b])}
    if a not in rows or b not in rows:
        raise NotFound("That version was not found.")
    old, new = rows[a], rows[b]
    diff = []
    for key in LIST_KEYS + NUMBER_KEYS:
        before, after = old.attributes.get(key), new.attributes.get(key)
        if before is None and after is None:
            continue
        entry = {"attribute": key, "before": before, "after": after, "changed": before != after}
        if key in LIST_KEYS:
            entry["added"] = [v for v in after or [] if v not in (before or [])]
            entry["removed"] = [v for v in before or [] if v not in (after or [])]
        diff.append(entry)
    weights = {k: [old.weights.get(k), new.weights.get(k)] for k in DEFAULT_WEIGHTS
               if old.weights.get(k) != new.weights.get(k)}
    return {"a": a, "b": b, "attributes": diff, "weights": weights}


# ---- personas and market-size preview (blueprint 18.2) -------------------------------------------

def set_personas(ws, icp, personas, actor):
    """The people to reach inside a matching company. Replaces the whole list."""
    if not isinstance(personas, list) or len(personas) > MAX_PERSONAS:
        raise Invalid(f"Give up to {MAX_PERSONAS} personas.", fields={"personas": ["Invalid."]})
    cleaned, names = [], set()
    for item in personas:
        name = str(item.get("name", "")).strip()[:80]
        roles = validate_attributes({k: item.get(k) or [] for k in ("job_titles", "seniorities")})
        if not name or name.lower() in names:
            raise Invalid("Every persona needs its own name.", fields={"personas": ["Name is missing or repeated."]})
        if not roles:
            raise Invalid(f"Give '{name}' at least one job title or seniority.",
                          fields={"personas": ["Titles or seniority are required."]})
        names.add(name.lower())
        cleaned.append({"name": name, "job_titles": roles.get("job_titles", []),
                        "seniorities": roles.get("seniorities", []), "notes": str(item.get("notes", "")).strip()[:500]})
    icp.personas = cleaned
    icp.save(update_fields=["personas"])
    _audit(ws, actor, "icp.personas_saved", icp, {"count": len(cleaned)})
    return cleaned


def _role_match(criteria, contact):
    title, level = (contact["job_title"] or "").lower(), (contact["seniority"] or "").lower()
    return (any(re.search(rf"(?<![a-z0-9]){re.escape(t.lower())}(?![a-z0-9])", title)
                for t in criteria.get("job_titles") or [])
            or level in {s.lower() for s in criteria.get("seniorities") or []} - {""})


def _fits(attributes, company):
    """Strict: every firmographic criterion the ICP states must fully match; an excluded term rules it out."""
    _, contributions = score_company(attributes, {}, company)
    return not any(c["attribute"] == "negative_keywords" for c in contributions) and all(
        c["match"] == 1 for c in contributions if c["attribute"] in FIRMOGRAPHIC)


def market_preview(ws, icp):
    """How much of *this workspace's own data* fits the current version. Not a total-market estimate."""
    from apps.contacts.services import role_rows
    from apps.leads.services import contact_ids_with_leads
    version = current_version(ws, icp)
    if version is None:
        raise RuleFailed("Save an ICP version first.")
    attributes = version.attributes
    used = [k for k in FIRMOGRAPHIC if k in attributes
            or (k == "employee_range" and ("employee_min" in attributes or "employee_max" in attributes))]
    if not used:
        raise RuleFailed("Add an industry, company size, location or revenue band to preview the market.")
    qs = companies.search(ws, {})
    total = qs.count()
    matching = [c for c in qs[:MAX_SCORED] if _fits(attributes, _company_dict(c))]
    contacts = role_rows(ws, [c.id for c in matching])
    leads = contact_ids_with_leads(ws, [c["id"] for c in contacts])

    def counts(rows):
        return {"contacts": len(rows),
                "verified_email": sum(1 for r in rows if r["email"] and r["email_status"] == "valid"),
                "already_leads": sum(1 for r in rows if r["id"] in leads)}

    roles = {k: attributes[k] for k in ("job_titles", "seniorities") if attributes.get(k)}
    return {
        "source": "workspace_data",
        "note": (f"Counts only the {total} companies already in this workspace. "
                 "It is not an estimate of the total market."),
        "version_no": version.version_no, "criteria_used": used,
        "companies_in_workspace": total, "companies_checked": min(total, MAX_SCORED),
        "matching_companies": len(matching),
        "all_contacts": counts(contacts),
        "target_contacts": counts([c for c in contacts if _role_match(roles, c)]) if roles else None,
        "personas": [{"name": p["name"], **counts([c for c in contacts if _role_match(p, c)])} for p in icp.personas],
    }


# ---- generation jobs (FR-ICP-01/02) -------------------------------------------------------------

@transaction.atomic
def request_generation(ws, actor, *, name, website_url="", description="", seed_company_ids=(),
                       target_goal="", icp=None):
    if not (website_url or description or seed_company_ids):
        raise Invalid("Give a website, a description or at least one seed company.",
                      fields={"website_url": ["Provide one of website, description or seed companies."]})
    if website_url and "://" not in website_url:
        website_url = f"https://{website_url}"
    if website_url and not website_url.lower().startswith(("http://", "https://")):
        raise Invalid("Enter a public http or https URL.", fields={"website_url": ["Invalid URL."]})
    if icp is None:
        source = "website" if website_url else "description" if description else "seed"
        icp = create(ws, actor, name=name, source_type=source, website_url=website_url, description=description)
    if seed_company_ids:
        set_seeds(ws, icp, seed_company_ids)
    snapshot = ICPSource.objects.create(workspace=ws, icp=icp, source_url=website_url, fetch_status="pending",
                                        source_type="website" if website_url else icp.source_type)
    job = ICPJob.objects.create(workspace=ws, icp=icp, request={
        "website_url": website_url, "description": description, "target_goal": target_goal,
        "seed_company_ids": [str(i) for i in seed_company_ids], "source_snapshot_id": str(snapshot.id),
        "actor_id": str(actor.id) if actor else None})
    outbox.emit(ws.id, "icp.generate", job, {"job_id": str(job.id)})
    return job, snapshot


def get_job(ws, id):
    pk = companies.valid_uuid(id)
    job = ICPJob.objects.filter(workspace_id=ws.id, id=pk).first() if pk else None
    if job is None:
        raise NotFound()
    return job


def run_job(ws, job_id):
    """Idempotent: only a queued job runs. Failures are recorded on the job, not raised."""
    job = ICPJob.objects.select_for_update().select_related("icp").filter(
        workspace_id=ws.id, id=job_id, status="queued").first()
    if job is None:
        return
    job.status = "running"
    try:
        with transaction.atomic():
            job.result = _generate(ws, job)
        job.status = "done"
    except APIError as exc:
        job.status, job.error = "failed", str(exc.detail)[:400]
    except Exception:
        log.exception("icp job %s failed", job.id)
        job.status, job.error = "failed", "Generation failed. Please try again."
    job.save(update_fields=["status", "result", "error"])


def _company_dict(c):
    return {"name": c.name, "industry": c.industry, "geography": c.geography, "employee_count": c.employee_count,
            "revenue_band": c.revenue_band, "description": c.description, "attributes": c.attributes}


INSTRUCTIONS = (
    "You draft an Ideal Customer Profile (the companies and buyers the described business should sell to). "
    "Reply with JSON: {\"attributes\": {industries, geographies, job_titles, seniorities, keywords, "
    "negative_keywords, revenue_bands, tech_stack, funding_stages: string arrays; employee_min, employee_max: "
    "integers}, \"rationale\": {attribute_name or employee_range: {text, confidence 0-1, sources: []}}, "
    "\"warnings\": []}. Give a rationale for every attribute, grounded only in the supplied data.")


def _generate(ws, job):
    from apps.ai_gateway.services import complete
    request, warnings = job.request, []
    snapshot = ICPSource.objects.filter(id=request.get("source_snapshot_id"), workspace_id=ws.id).first()
    website_text, urls, sources = "", [], []
    if url := request.get("website_url"):
        pages = extraction.fetch_site(url)
        for index, page in enumerate(pages):
            row = snapshot if index == 0 and snapshot else ICPSource(workspace=ws, icp=job.icp,
                                                                     source_type="website")
            row.source_url, row.fetch_status = page["url"][:500], page["status"][:20]
            row.content_hash, row.excerpt, row.retrieved_at = page["hash"], page["text"][:2000], timezone.now()
            row.save()
            sources.append({"id": str(row.id), "url": page["url"], "status": page["status"],
                            "retrieved_at": row.retrieved_at.isoformat()})
            if page["status"] == "ok":
                website_text += f" {page['title']}. {page['text']}"
                urls.append(page["url"])
        if not urls:
            reason = pages[0]["status"].replace("_", " ")
            warnings.append(f"The website could not be read ({reason}).")
    elif snapshot:
        snapshot.excerpt, snapshot.fetch_status = request.get("description", "")[:2000], "ok"
        snapshot.save(update_fields=["excerpt", "fetch_status"])
    seeds = [_company_dict(c) for c in seed_companies(ws, job.icp)]
    description = request.get("description", "")
    if not (website_text.strip() or description or seeds):
        raise Invalid("Nothing could be read from the website. Add a description or seed companies.")

    def fallback():
        return drafting.draft(website_text=website_text, description=description, seeds=seeds,
                              source_urls=urls, target_goal=request.get("target_goal", ""))

    seed_lines = "\n".join(f"- {s['name']} | {s['industry']} | {s['employee_count']} | {s['geography']}"
                           for s in seeds[:30])
    data = (f"Goal: {request.get('target_goal', '')}\nDescription: {description}\n"
            f"Seed accounts:\n{seed_lines}\nWebsite text:\n{website_text[:30000]}")
    result = complete(ws, purpose="icp", instructions=INSTRUCTIONS, data=data, fallback=fallback, run_id=job.id)
    local = fallback()
    attributes = validate_attributes(result.output.get("attributes") or {}, strict=False)
    rationale = clean_rationale(result.output.get("rationale"))
    if not attributes:
        attributes, rationale = local["attributes"], local["rationale"]
        warnings.append("The model returned no usable attributes, so the rule-based draft is shown.")
    for key in attributes:
        name = "employee_range" if key in NUMBER_KEYS else key
        rationale.setdefault(name, {"text": "No explanation was returned. Please review this value.",
                                    "confidence": 0.2, "sources": []})
    extra = result.output.get("warnings")
    warnings += [str(w)[:300] for w in extra[:10]] if isinstance(extra, list) else local["warnings"]
    return {"attributes": attributes, "rationale": rationale, "weights": dict(DEFAULT_WEIGHTS),
            "warnings": warnings, "sources": sources, "model": f"{result.provider}:{result.model}",
            "model_version": lexicon.VERSION if result.provider == "local" else result.model}


def refresh_check(ws, icp):
    """FR-ICP-08: re-run generation only when the website content changed."""
    if not icp.website_url:
        raise RuleFailed("This ICP has no website to check.")
    previous = (ICPSource.objects.filter(workspace_id=ws.id, icp=icp, fetch_status="ok", source_type="website")
                .order_by("retrieved_at"))
    last = {s.source_url: s.content_hash for s in previous}
    page = extraction.fetch_page(icp.website_url)
    if page["status"] != "ok":
        raise RuleFailed(f"The website could not be read ({page['status'].replace('_', ' ')}).")
    old = last.get(page["url"][:500])
    return {"changed": old is None or old != page["hash"]}


def refresh(ws, icp, actor):
    state = refresh_check(ws, icp)
    if state["changed"]:
        job, _ = request_generation(ws, actor, name=icp.name, website_url=icp.website_url,
                                    description=icp.description, icp=icp)
        state["job_id"] = str(job.id)
    return state


def stale_active_icps(ws, days=7):
    cutoff = timezone.now() - timedelta(days=days)
    fresh = ICPSource.objects.filter(workspace_id=ws.id, retrieved_at__gt=cutoff).values("icp_id")
    return list(ICP.objects.filter(workspace_id=ws.id, status="active").exclude(website_url="")
                .exclude(id__in=fresh)[:5])


# ---- fit scoring and lookalikes (FR-ICP-04/05/07) -----------------------------------------------

def _embeddings_for(ws, rows):
    """Cached on the company; recomputed only when its text or the embedder changes."""
    embedder = get_embedder()
    texts = [company_text(_company_dict(c)) for c in rows]
    keys = [f"{embedder.name}:{hashlib.sha1(t.encode(), usedforsecurity=False).hexdigest()[:16]}" for t in texts]
    missing = [i for i, c in enumerate(rows) if c.embedding_model != keys[i] or c.embedding is None]
    if missing:
        for i, vector in zip(missing, embedder.embed([texts[i] for i in missing])):
            rows[i].embedding, rows[i].embedding_model = vector, keys[i]
            companies.set_embedding(ws, rows[i].id, vector, keys[i])
    return embedder, [c.embedding for c in rows]


def _store(ws, version, method, scored):
    CompanyFitScore.objects.bulk_create(
        [CompanyFitScore(workspace=ws, company_id=cid, icp_version=version, method=method, score=score,
                         contributions=contributions) for cid, score, contributions in scored],
        update_conflicts=True, unique_fields=["company", "icp_version", "method"],
        update_fields=["score", "contributions"], batch_size=500)


def _score_rows(ws, version, rows, method, seeds=()):
    if method == "rules":
        return [(c.id, *score_company(version.attributes, version.weights, _company_dict(c))) for c in rows]
    embedder, vectors = _embeddings_for(ws, rows)
    if seeds:
        _, seed_vectors = _embeddings_for(ws, list(seeds))
        query = [sum(col) / len(seed_vectors) for col in zip(*seed_vectors)]
        basis = f"similarity to {len(seed_vectors)} seed accounts"
    else:
        query = embedder.embed([icp_text(version.attributes, version.icp.description)])[0]
        basis = "similarity to the ICP description"
    return [(c.id, round(max(sim, 0) * 100, 2),
             [{"attribute": "embedding", "match": round(sim, 4), "points": round(max(sim, 0) * 100, 2),
               "detail": f"{basis} ({embedder.name})"}])
            for c, sim in zip(rows, embedder.similarity(query, vectors))]


@transaction.atomic
def score(ws, version, *, company_ids=None, method="rules", actor=None):
    from apps.leads.services import set_fit_scores
    if method not in ("rules", "embedding"):
        raise Invalid("Method must be rules or embedding.", fields={"method": ["Unknown."]})
    qs = companies.search(ws, {"ids": ",".join(map(str, company_ids))} if company_ids else {})
    rows = list(qs[:MAX_SCORED])
    scored = _score_rows(ws, version, rows, method, seed_companies(ws, version.icp) if method == "embedding" else ())
    _store(ws, version, method, scored)
    if method == "rules":
        set_fit_scores(ws, {cid: s for cid, s, _ in scored}, version.id)
    _audit(ws, actor, "icp.scored", version, {"companies": len(scored), "method": method})
    cache.invalidate(ws.id, "companies")
    return len(scored)


def fit_scores(ws, version, method="rules"):
    return (CompanyFitScore.objects.filter(workspace_id=ws.id, icp_version=version, method=method)
            .select_related("company").order_by("-score", "company__name"))


def fit_scores_for(ws, version_id, company_list):
    """{company_id: rule score}; used when leads are created against an ICP version."""
    if not version_id or not company_list:
        return {}
    version = require_version(ws, version_id)
    unique = {c.id: c for c in company_list if c is not None}
    scored = _score_rows(ws, version, list(unique.values()), "rules")
    try:
        with transaction.atomic():
            _store(ws, version, "rules", scored)
    except IntegrityError:
        raise Conflict("The companies changed while scoring. Try again.")
    return {cid: s for cid, s, _ in scored}


def lookalikes(ws, *, icp=None, seed_company_ids=(), method="embedding", limit=25, filters=None):
    """Ranked accounts similar to the seeds (or to the ICP when there are none)."""
    if method not in ("rules", "embedding"):
        raise Invalid("Method must be rules or embedding.", fields={"method": ["Unknown."]})
    seeds = companies.get_many(ws, seed_company_ids) if seed_company_ids else (
        seed_companies(ws, icp) if icp else [])
    if seed_company_ids and len(seeds) != len(set(map(str, seed_company_ids))):
        raise NotFound("One of the seed companies was not found.")
    version = current_version(ws, icp) if icp else None
    if not seeds and version is None:
        raise RuleFailed("Choose seed companies, or an ICP with a saved version.")
    if version is None:  # seeds only: derive the criteria from them
        attributes = validate_attributes(
            drafting.draft(seeds=[_company_dict(c) for c in seeds])["attributes"], strict=False)
        attributes.pop("negative_keywords", None)
        version = ICPVersion(workspace=ws, icp=ICP(description=""), attributes=attributes, weights={})
    exclude = {c.id for c in seeds}
    rows = [c for c in companies.search(ws, filters or {})[:MAX_SCORED] if c.id not in exclude]
    scored = _score_rows(ws, version, rows, method, seeds if method == "embedding" else ())
    by_id = {c.id: c for c in rows}
    ranked = sorted(scored, key=lambda s: (-s[1], by_id[s[0]].name))[:limit]
    return [(by_id[cid], value, contributions) for cid, value, contributions in ranked]


def extract_company_facts(domain):
    """FR-ENR-11: description, industry and tools named on a company's public pages."""
    page = extraction.fetch_page(f"https://{domain}")
    if page["status"] != "ok" or not page["text"]:
        return {}
    text = f"{page['title']} {page['text']}".lower()
    found = drafting.draft(website_text=text)["attributes"]
    facts = {"description": page["text"][:500], "tech_stack": found.get("tech_stack")}
    if found.get("industries"):
        facts["industry"] = found["industries"][0]
    return facts


def embedding_similarity(attributes, company_dicts, description=""):
    """Unstored ICP-to-company similarity (used by the research script)."""
    embedder = get_embedder()
    query = embedder.embed([icp_text(attributes, description)])[0]
    return embedder.similarity(query, embedder.embed([company_text(c) for c in company_dicts]))


def research_versions():
    return {"local_model": lexicon.VERSION, "embedder": get_embedder().name}


def export_tables(ws):
    """This module's part of the workspace data export (no secrets)."""
    from shared.export import rows

    from . import models as m
    return {
        "icps": rows(m.ICP, ws, "name source_type status website_url description created_by current_version personas"),
        "icp_versions": rows(m.ICPVersion, ws, "icp version_no attributes rationale weights model_name created_by"),
        "icp_sources": rows(m.ICPSource, ws, "icp source_url source_type retrieved_at excerpt fetch_status"),
        "fit_scores": rows(m.CompanyFitScore, ws, "company icp_version score method contributions"),
    }
