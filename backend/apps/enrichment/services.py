"""EnrichmentOrchestrator: credentials, estimate, waterfall runs, cost ledger (FR-ENR-01..10)."""
import hashlib
import json
import logging
import time
from datetime import timedelta
from decimal import Decimal

from django.db import DataError, IntegrityError, transaction
from django.db.models import F, Sum
from django.utils import timezone

from apps.companies import services as companies
from apps.contacts import services as contacts
from apps.leads import services as leads
from shared import cache, crypto, outbox
from shared.errors import APIError, Invalid, NotFound, RateLimited, RuleFailed
from shared.ratelimit import hit

from . import ordering, providers
from .models import (EnrichmentCache, EnrichmentEstimate, EnrichmentResult, EnrichmentRun, ProviderCredential,
                     ProviderStat)
from .verification import verify_email

log = logging.getLogger("worker")

CREDENTIAL_PROVIDERS = ("apollo", "hunter", "pdl", "anthropic", "openai", "twilio")
CONFIG_KEYS = {"account_sid", "from_number", "messaging_service_sid"}
MAX_LEADS = 5000
CHUNK = 10
ESTIMATE_TTL = timedelta(minutes=15)
ACTIVE = ("queued", "running")
RETRIES = 3
REAL_CALLS_PER_MINUTE = 50
CONTACT_FIELDS = ("verified_email", "phone", "job_title", "seniority", "linkedin_url")


# ---- credentials (FR-WS-08, FR-AI-10) -----------------------------------------------------------

def _credential_row(ws, provider):
    return ProviderCredential.objects.filter(workspace_id=ws.id, provider=provider, status="active").first()


def get_credential(ws, provider):
    row = _credential_row(ws, provider)
    if row is None:
        return None
    return crypto.decrypt(row.encrypted_secret, str(ws.id)), row.config


@transaction.atomic
def store_credential(ws, actor, *, provider, secret, label="", config=None):
    from apps.audit.services import record
    if provider not in CREDENTIAL_PROVIDERS:
        raise Invalid("Unknown provider.", fields={"provider": ["Unknown."]})
    secret = (secret or "").strip()
    if len(secret) < 8 or len(secret) > 500 or any(c.isspace() for c in secret):
        raise Invalid("Paste the complete API key.", fields={"secret": ["Invalid key."]})
    config = config or {}
    if set(config) - CONFIG_KEYS or not all(isinstance(v, str) and len(v) <= 100 for v in config.values()):
        raise Invalid("Unsupported settings.", fields={"config": [f"Allowed: {', '.join(sorted(CONFIG_KEYS))}."]})
    ProviderCredential.objects.filter(workspace_id=ws.id, provider=provider).delete()  # rotate
    row = ProviderCredential.objects.create(
        workspace=ws, provider=provider, label=label[:80], encrypted_secret=crypto.encrypt(secret, str(ws.id)),
        masked_suffix=crypto.mask(secret), config=config, created_by=actor)
    record(ws, actor, "provider_credential.stored", row, {"provider": provider})
    return row


def delete_credential(ws, actor, credential_id):
    from apps.audit.services import record
    row = ProviderCredential.objects.filter(workspace_id=ws.id, id=credential_id).first()
    if row is None:
        raise NotFound()
    record(ws, actor, "provider_credential.deleted", row, {"provider": row.provider})
    row.delete()


def adapter_for(ws, name):
    credential = get_credential(ws, name) if name in providers.PAID else None
    return providers.build(name, credential[0] if credential else None)


# ---- planning -----------------------------------------------------------------------------------

def _stats_map(ws):
    return {(s.provider, s.field_name): (s.attempts, s.hits)
            for s in ProviderStat.objects.filter(workspace_id=ws.id)}


def _plan(ws, fields, mode, allowed):
    if mode not in ordering.MODES:
        raise Invalid("Unknown provider mode.", fields={"provider_mode": ["Unknown."]})
    bad = [f for f in fields if f not in providers.FIELDS]
    if bad or not fields:
        raise Invalid("Choose at least one supported field.", fields={"fields": [f"Unsupported: {bad}"]})
    allowed = list(dict.fromkeys(allowed or providers.DEFAULT_ORDER))
    if set(allowed) - set(providers.DEFAULT_ORDER):
        raise Invalid("Unknown provider.", fields={"providers": ["Unknown."]})
    adapters = {name: adapter_for(ws, name) for name in allowed}
    # Statistics are kept per concrete source, so sandbox results never train the real ordering.
    stats = {(a.base, f): v for (p, f), v in _stats_map(ws).items() for a in adapters.values() if p == a.name}
    order = ordering.base_order(allowed, mode, fields, stats, providers.PRICES, providers.SUPPORTS)
    if not order:
        raise Invalid("None of the chosen providers supply those fields.", fields={"fields": ["No provider."]})
    return order, adapters, stats


def _subject(lead):
    contact, company = lead.contact, lead.company or (lead.contact.company if lead.contact else None)
    return {"first_name": contact.first_name if contact else "", "last_name": contact.last_name if contact else "",
            "email": (contact.email or "") if contact else "",
            "linkedin_url": contact.linkedin_url if contact else "",
            "company_name": company.name if company else "",
            "domain": (company.normalized_domain or "") if company else ""}


def _cache_key(subject):
    # Name + company stays stable after enrichment discovers the address, so the cache keeps matching.
    place = subject["domain"] or subject["company_name"]
    stable = subject["first_name"] and subject["last_name"] and place
    identity = "|".join((subject["first_name"], subject["last_name"], place)) if stable else (
        subject["email"] or f"company|{place}")
    return hashlib.sha256(identity.lower().encode()).hexdigest()


def missing_fields(lead, fields):
    contact, company = lead.contact, lead.company or (lead.contact.company if lead.contact else None)
    out = []
    for name in fields:
        if name in CONTACT_FIELDS:
            if contact is None:
                continue
            if name == "verified_email":
                have = bool(contact.email) and contact.email_status == "valid"
            else:
                have = bool(getattr(contact, name))
        elif name == "company_size":
            have = company is None or company.employee_count is not None
        elif name == "tech_stack":
            have = company is None or bool(company.attributes.get("tech_stack"))
        else:
            have = company is None or bool(getattr(company, name))
        if not have:
            out.append(name)
    return out


def _cached(ws, provider, key, ttl_days):
    now = timezone.now()
    return EnrichmentCache.objects.filter(workspace_id=ws.id, provider=provider, key_hash=key, expires_at__gt=now,
                                          retrieved_at__gt=now - timedelta(days=ttl_days)).first()


def _budget(ws):
    from apps.billing.services import limit, remaining, used
    reserved = Decimal(0)
    for run in EnrichmentRun.objects.filter(workspace_id=ws.id, status__in=ACTIVE):
        reserved += max(run.budget_cap - run.actual_cost, Decimal(0))
    return {"cap": float(limit(ws, "enrichment_usd") or 0), "used": float(used(ws, "enrichment_usd")),
            "reserved": float(reserved),
            "available": float(max(remaining(ws, "enrichment_usd") - reserved, Decimal(0)))}


@transaction.atomic
def estimate(ws, actor, *, fields, lead_ids=None, lead_list_id=None, provider_mode="hit_rate_per_cost",
             provider_names=None, max_spend=None, random_seed=0, cache_ttl_days=30):
    """Expected cost = price x chance the provider is still needed; cached answers are free."""
    if lead_list_id:
        from apps.lists import services as lists
        ids = lists.lead_ids(ws, lists.require(ws, lead_list_id))
    elif lead_ids:
        ids = [r.id for r in leads.get_many(ws, lead_ids)]
        if len(ids) != len(set(map(str, lead_ids))):
            raise NotFound("One of the leads was not found.")
    else:
        raise Invalid("Choose a list or some leads.", fields={"lead_list_id": ["Required."]})
    if not ids:
        raise RuleFailed("There are no leads to enrich.")
    if len(ids) > MAX_LEADS:
        raise RuleFailed(f"A run is limited to {MAX_LEADS} leads.")
    fields = list(dict.fromkeys(fields))
    order, adapters, stats = _plan(ws, fields, provider_mode, provider_names)
    expected, worst, hits, work = Decimal(0), Decimal(0), 0, 0
    for lead in leads.get_many(ws, ids):
        wanted = missing_fields(lead, fields)
        if not wanted:
            continue
        work += 1
        key = _cache_key(_subject(lead))
        need = {f: 1.0 for f in wanted}  # probability each field is still missing
        for name in ordering.order_for(lead.id, provider_mode, order, random_seed):
            adapter = adapters[name]
            useful = [f for f in need if f in adapter.supports]
            if not useful:
                continue
            entry = _cached(ws, adapter.name, key, cache_ttl_days)
            if entry:
                hits += 1
                for f in useful:
                    if f in entry.data.get("fields", {}):
                        need.pop(f)
                continue
            chance = max(need[f] for f in useful)
            expected += adapter.price * Decimal(str(round(chance, 4)))
            worst += adapter.price
            for f in useful:
                need[f] *= 1 - ordering.hit_rate(stats, name, [f])
    budget = _budget(ws)
    expected, worst = expected.quantize(Decimal("0.0001")), worst.quantize(Decimal("0.0001"))
    request = {"fields": fields, "provider_mode": provider_mode, "providers": order,
               "random_seed": int(random_seed), "cache_ttl_days": int(cache_ttl_days),
               "max_spend": str(max_spend) if max_spend is not None else None}
    row = EnrichmentEstimate.objects.create(
        workspace=ws, request=request, lead_ids=[str(i) for i in ids], estimated_cost=expected,
        cache_hits=hits, expires_at=timezone.now() + ESTIMATE_TTL)
    return {"estimate_id": str(row.id), "lead_count": len(ids), "leads_needing_data": work,
            "estimated_cost": float(expected), "max_cost": float(worst), "cache_hits": hits,
            "provider_order": order,
            "providers": [{"provider": adapters[n].name, "sandbox": adapters[n].sandbox,
                           "unit_cost": float(adapters[n].price),
                           "hit_rate": round(ordering.hit_rate(stats, n, [f for f in fields
                                                                           if f in adapters[n].supports]), 3)}
                          for n in order],
            "budget": budget, "expires_at": row.expires_at,
            "note": "This estimate is not binding: provider pricing and hit rates can differ. "
                    "Spending never exceeds the budget cap."}


@transaction.atomic
def start_run(ws, actor, *, estimate_id, confirm=False, max_spend=None):
    """Accepting a run reserves its budget under the meter lock, so parallel runs cannot overspend."""
    from apps.audit.services import record
    from apps.billing.services import lock_meter
    if confirm is not True:
        raise Invalid("Confirm the estimated cost to start.", fields={"confirm": ["Required."]})
    pk = companies.valid_uuid(estimate_id)
    est = (EnrichmentEstimate.objects.select_for_update().filter(workspace_id=ws.id, id=pk).first()) if pk else None
    if est is None:
        raise NotFound("That estimate was not found.")
    if est.expires_at < timezone.now():
        raise RuleFailed("The estimate expired. Request a new one.", code="estimate_expired")
    lock_meter(ws, "enrichment_usd")
    available = Decimal(str(_budget(ws)["available"]))
    requested = max_spend if max_spend is not None else est.request.get("max_spend")
    cap = min(Decimal(str(requested)), available) if requested is not None else available
    if est.estimated_cost > 0 and cap < min(p for p in providers.PRICES.values() if p > 0):
        raise RuleFailed("The enrichment budget for this month is used up.", code="cap_reached")
    r = est.request
    run = EnrichmentRun.objects.create(
        workspace=ws, created_by=actor, fields=r["fields"], lead_ids=est.lead_ids, provider_mode=r["provider_mode"],
        provider_order=r["providers"], random_seed=r["random_seed"], budget_cap=max(cap, Decimal(0)),
        estimated_cost=est.estimated_cost, total=len(est.lead_ids))
    est.delete()
    outbox.emit(ws.id, "enrichment.run", run, {"run_id": str(run.id), "cache_ttl_days": r["cache_ttl_days"]})
    record(ws, actor, "enrichment.started", run, {"leads": run.total, "budget_cap": str(run.budget_cap)})
    return run


def get_run(ws, run_id):
    pk = companies.valid_uuid(run_id)
    run = EnrichmentRun.objects.filter(workspace_id=ws.id, id=pk).first() if pk else None
    if run is None:
        raise NotFound("That run was not found.")
    return run


@transaction.atomic
def cancel_run(ws, actor, run_id):
    from apps.audit.services import record
    run = get_run(ws, run_id)
    updated = EnrichmentRun.objects.filter(id=run.id, status__in=ACTIVE).update(
        status="cancelled", completed_at=timezone.now())
    if not updated:
        raise RuleFailed("This run has already finished.")
    record(ws, actor, "enrichment.cancelled", run)
    run.refresh_from_db()
    return run


# ---- execution ----------------------------------------------------------------------------------

def _sleep(seconds):
    time.sleep(seconds)


def _call(adapter, subject):
    """Retry with exponential backoff, honouring Retry-After (FR-ENR-09)."""
    for attempt in range(RETRIES):
        try:
            return adapter.lookup(subject)
        except (AttributeError, KeyError, TypeError, IndexError, ValueError):
            raise providers.ProviderError("unexpected response shape")
        except providers.RetryableError as exc:
            if attempt == RETRIES - 1:
                raise
            _sleep(min(exc.retry_after or 0.5 * 2 ** attempt, 5))


def _bump_stats(ws, adapter, wanted, found, cost):
    for index, name in enumerate(wanted):
        stat, _ = ProviderStat.objects.get_or_create(workspace=ws, provider=adapter.name, field_name=name)
        ProviderStat.objects.filter(id=stat.id).update(
            attempts=F("attempts") + 1, hits=F("hits") + (1 if name in found else 0),
            spend=F("spend") + (cost if index == 0 else 0))


def _apply(ws, lead, adapter, found, email_status, confidence, wanted):
    """Write found values through the owning services. Returns (fields filled, email status)."""
    filled, status = [], None
    contact, company = lead.contact, lead.company or (lead.contact.company if lead.contact else None)
    mode = "fill" if adapter.sandbox else "smart"
    company_data = {}
    for name in wanted:
        value = found.get(name)
        if value in (None, "", []):
            continue
        try:
            with transaction.atomic():
                if name == "verified_email" and contact is not None:
                    email = contacts.normalize_email(value)
                    status = email_status or verify_email(email)[0]
                    if status == "invalid" and contact.email:
                        continue
                    if contact.email != email:
                        replace = not contact.email or contact.email_status == "invalid"
                        if not replace:
                            continue
                        contacts.apply_update(ws, contact, {"email": email}, provider=adapter.name,
                                              confidence=confidence, mode="overwrite")
                    contacts.set_email_status(ws, contact, status, provider=adapter.name)
                    if status == "valid":
                        filled.append(name)
                elif name in CONTACT_FIELDS and contact is not None:
                    if contacts.apply_update(ws, contact, {name: value}, provider=adapter.name,
                                             confidence=confidence, mode=mode):
                        filled.append(name)
                elif company is not None:
                    if name == "company_size":
                        company_data["employee_count"] = value
                    elif name == "tech_stack":
                        company_data["attributes"] = {"tech_stack": value}
                    else:
                        company_data[name] = value
                    filled.append(name)
        except (APIError, IntegrityError, DataError, ValueError, TypeError) as exc:  # e.g. duplicate address
            log.info("enrichment value skipped for %s: %s", name, getattr(exc, "detail", type(exc).__name__))
    if company_data:
        try:
            with transaction.atomic():
                companies.apply_update(ws, company, company_data, provider=adapter.name, confidence=confidence,
                                       mode=mode)
        except (APIError, IntegrityError, DataError, ValueError, TypeError) as exc:
            log.info("enrichment company update skipped: %s", getattr(exc, "detail", type(exc).__name__))
    return filled, status


def _enrich_lead(ws, run, lead, adapters, ttl_days, spent):
    """Returns (had_error, stop_reason). Stops are returned, never raised, so paid lookups stay recorded."""
    from apps.billing.services import check_cap, record_usage
    from apps.compliance.services import is_suppressed
    from apps.platform_admin.services import alert
    contact = lead.contact
    if contact and contact.email:
        if is_suppressed(ws.id, contact.email):
            return False, None
        if "verified_email" in run.fields and contact.email_status == "unknown":
            status, detail = verify_email(contact.email)  # free check before any paid lookup
            contacts.set_email_status(ws, contact, status, detail=detail)
    errored = False
    subject = _subject(lead)
    key = _cache_key(subject)
    wanted = missing_fields(lead, run.fields)
    for name in ordering.order_for(lead.id, run.provider_mode, run.provider_order, run.random_seed):
        adapter = adapters[name]
        useful = [f for f in wanted if f in adapter.supports]
        if not useful:
            continue
        if EnrichmentRun.objects.filter(id=run.id, status="cancelled").exists():
            return errored, "cancelled"
        entry = _cached(ws, adapter.name, key, ttl_days)
        cost = Decimal(0)
        if entry:
            found, email_status, confidence = (entry.data.get("fields", {}), entry.data.get("email_status"),
                                               entry.data.get("confidence", 0.6))
            kind = "cached"
        else:
            price = adapter.price
            if price > 0:
                if run.actual_cost + spent[0] + price > run.budget_cap:
                    return errored, "budget_stopped"
                try:
                    check_cap(ws, "enrichment_usd", price)  # re-checked before every paid call
                except RuleFailed:
                    return errored, "budget_stopped"
            if not adapter.sandbox and name != "crawler":
                try:
                    hit("provider", f"{ws.id}:{name}", REAL_CALLS_PER_MINUTE, 60)
                except RateLimited as exc:
                    return errored, f"deferred:{int(exc.wait)}"
            try:
                result = _call(adapter, subject)
            except providers.ProviderError as exc:
                alert(ws.id, "provider", f"{adapter.name} lookups are failing: {str(exc)[:200]}")
                EnrichmentResult.objects.create(workspace=ws, run=run, lead=lead, provider=adapter.name,
                                                status="error", error=str(exc)[:300])
                errored = True
                continue
            found, email_status, confidence = result.fields, result.email_status, result.confidence
            found = json.loads(json.dumps(found, default=str))
            cost = price
            if cost > 0:
                record_usage(ws, "enrichment_usd", cost, "enrichment", run.id,
                             key=f"enr:{run.id}:{lead.id}:{adapter.name}")
                spent[0] += cost
            EnrichmentCache.objects.update_or_create(
                workspace=ws, provider=adapter.name, key_hash=key,
                defaults={"data": {"fields": found, "email_status": email_status, "confidence": confidence},
                          "retrieved_at": timezone.now(),
                          "expires_at": timezone.now() + timedelta(days=ttl_days)})
            _bump_stats(ws, adapter, useful, found, cost)
            kind = "hit" if any(f in found for f in useful) else "miss"
        filled, status = _apply(ws, lead, adapter, found, email_status, confidence, useful)
        EnrichmentResult.objects.create(
            workspace=ws, run=run, lead=lead, provider=adapter.name, status=kind, cost=cost,
            result={"fields": {f: found[f] for f in useful if f in found}, "applied": filled,
                    "email_status": status, "sandbox": adapter.sandbox,
                    "quality_score": lead.contact.attributes.get("quality_score") if lead.contact else None})
        wanted = [f for f in wanted if f not in filled]
        if not wanted:
            break
    return errored, None


def _finish(ws, run, status, errored):
    from apps.tenancy.services import notify
    if status == "completed" and errored:
        status = "partial"
    done = EnrichmentRun.objects.filter(id=run.id, status__in=ACTIVE).update(
        status=status, completed_at=timezone.now())
    if done and status == "budget_stopped":
        notify(ws.id, "enrichment.budget", "Enrichment stopped at the budget cap",
               f"{run.processed} of {run.total} leads were processed.", f"/app/w/{ws.id}/enrichment/runs/{run.id}",
               user_id=run.created_by_id)
    elif done:
        notify(ws.id, "enrichment.done", "Enrichment finished", f"{run.processed} of {run.total} leads processed.",
               f"/app/w/{ws.id}/enrichment/runs/{run.id}", user_id=run.created_by_id)


@transaction.atomic
def execute_chunk(ws, run_id, ttl_days=30):
    """Process the next leads of a run; re-queues itself until finished. Safe to deliver twice."""
    from django.db import connection
    run = EnrichmentRun.objects.filter(workspace_id=ws.id, id=run_id).first()
    if run is None or run.status not in ACTIVE:
        return
    with connection.cursor() as cur:  # one worker per run
        cur.execute("SELECT pg_try_advisory_xact_lock(hashtext(%s))", [f"enrichment:{run.id}"])
        if not cur.fetchone()[0]:
            return
    run.refresh_from_db()
    if run.status not in ACTIVE:
        return
    EnrichmentRun.objects.filter(id=run.id, status="queued").update(status="running", started_at=timezone.now())
    adapters = {name: adapter_for(ws, name) for name in run.provider_order}
    batch = run.lead_ids[run.processed:run.processed + CHUNK]
    by_id = {str(x.id): x for x in leads.get_many(ws, batch)}
    spent, outcome, delay, processed = [Decimal(0)], None, 0, run.processed
    errored = EnrichmentResult.objects.filter(run=run, status="error").exists()
    for lead_id in batch:
        lead = by_id.get(lead_id)
        before = spent[0]
        try:
            with transaction.atomic():
                had_error, stop = _enrich_lead(ws, run, lead, adapters, ttl_days, spent) if lead else (False, None)
        except Exception:
            log.exception("enrichment failed for lead %s", lead_id)
            spent[0] = before
            EnrichmentResult.objects.create(workspace=ws, run=run, lead=lead, provider="-", status="error",
                                            error="Unexpected error for this lead.")
            had_error, stop = True, None
        errored = errored or had_error
        if stop:
            outcome = stop
            if stop.startswith("deferred"):
                outcome, delay = "deferred", int(stop.split(":")[1]) or 60
            break
        processed += 1
    # The ledger is the source of truth for what the run has cost.
    total = EnrichmentResult.objects.filter(run=run).aggregate(t=Sum("cost"))["t"] or Decimal(0)
    run.processed, run.actual_cost = processed, total
    EnrichmentRun.objects.filter(id=run.id).update(processed=processed, actual_cost=total)
    leads.invalidate(ws)
    cache.invalidate(ws.id, "enrichment")
    if outcome == "budget_stopped":
        _finish(ws, run, "budget_stopped", errored)
    elif outcome == "cancelled":
        return
    elif processed >= run.total and outcome is None:
        _finish(ws, run, "completed", errored)
    else:
        event = outbox.emit(ws.id, "enrichment.run", run, {"run_id": str(run.id), "cache_ttl_days": ttl_days})
        if delay:
            event.available_at = timezone.now() + timedelta(seconds=delay)
            event.save(update_fields=["available_at"])


# ---- reporting ----------------------------------------------------------------------------------

def run_summary(ws, run):
    rows = EnrichmentResult.objects.filter(workspace_id=ws.id, run=run)
    path = {}
    verified = set()
    qualities = {}
    for provider, status, cost, result, lead_id in rows.values_list("provider", "status", "cost", "result",
                                                                    "lead_id"):
        item = path.setdefault(provider, {"provider": provider, "hit": 0, "miss": 0, "cached": 0, "error": 0,
                                          "cost": Decimal(0), "sandbox": provider.endswith("-sandbox")})
        item[status] += 1
        item["cost"] += cost
        if result.get("email_status") == "valid":
            verified.add(lead_id)
        if result.get("quality_score") is not None:
            qualities[lead_id] = result["quality_score"]
    position = {name: i for i, name in enumerate(run.provider_order)}
    return {"provider_path": [{**v, "cost": float(v["cost"])} for v in sorted(
                path.values(), key=lambda v: position.get(v["provider"].removesuffix("-sandbox"), 99))],
            "verified_emails": len(verified),
            "cost_per_verified_email": float(run.actual_cost / len(verified)) if verified else None,
            "average_quality_score": round(sum(qualities.values()) / len(qualities)) if qualities else None,
            "errors": rows.filter(status="error").count()}


def ensure_verified(ws, contact):
    """FR-ENR-04: an address that was never checked is verified (and stored) before it is mailed."""
    if contact.email and contact.email_status == "unknown" and not contact.attributes.get("email_check"):
        status, detail = verify_email(contact.email)
        contacts.set_email_status(ws, contact, status, detail=detail)


def results(ws, run):
    return EnrichmentResult.objects.filter(workspace_id=ws.id, run=run).order_by("created_at", "id")


def stats(ws):
    """FR-ENR-07."""
    def load():
        spend = EnrichmentRun.objects.filter(workspace_id=ws.id).aggregate(t=Sum("actual_cost"))["t"] or Decimal(0)
        verified = (EnrichmentResult.objects.filter(workspace_id=ws.id, result__email_status="valid")
                    .values("lead_id").order_by().distinct().count())
        by_provider = {}
        for s in ProviderStat.objects.filter(workspace_id=ws.id):
            p = by_provider.setdefault(s.provider, {"provider": s.provider, "attempts": 0, "hits": 0, "spend": 0.0})
            p["attempts"] += s.attempts
            p["hits"] += s.hits
            p["spend"] = round(p["spend"] + float(s.spend), 4)
        for p in by_provider.values():
            p["hit_rate"] = round(p["hits"] / p["attempts"], 3) if p["attempts"] else 0.0
            p["sandbox"] = p["provider"].endswith("-sandbox")
        return {"cost_per_verified_email": round(float(spend) / verified, 4) if verified else None,
                "field_coverage": leads.coverage(ws), "verified": verified, "total_spend": float(spend),
                "by_provider": sorted(by_provider.values(), key=lambda p: p["provider"]),
                "bounce_rate": _bounce_rate(ws)}
    return cache.remember(ws.id, "enrichment", "stats", 60, load)


def _bounce_rate(ws):
    try:
        from apps.sending.services import metrics
    except ImportError:
        return None
    data = metrics(ws)
    return round(data["bounced"] / data["sent"], 4) if data.get("sent") else None


# ---- DSAR ---------------------------------------------------------------------------------------

def results_for_leads(ws, lead_ids):
    rows = EnrichmentResult.objects.filter(workspace_id=ws.id, lead_id__in=lead_ids).order_by("created_at")
    return [{"provider": r.provider, "status": r.status, "data": r.result.get("fields", {}),
             "retrieved_at": r.created_at.isoformat()} for r in rows[:1000]]


def erase_person(ws, email, lead_ids):
    count = EnrichmentCache.objects.filter(workspace_id=ws.id,
                                           key_hash=hashlib.sha256(email.encode()).hexdigest()).delete()[0]
    count += EnrichmentCache.objects.filter(workspace_id=ws.id, data__fields__verified_email=email).delete()[0]
    for lead in leads.get_many(ws, lead_ids):
        count += EnrichmentCache.objects.filter(workspace_id=ws.id, key_hash=_cache_key(_subject(lead))).delete()[0]
    count += EnrichmentResult.objects.filter(workspace_id=ws.id, lead_id__in=lead_ids).delete()[0]
    return count


def purge_expired(ws):
    now = timezone.now()
    # A run whose worker event was dead-lettered must not hold budget forever.
    EnrichmentRun.objects.filter(workspace_id=ws.id, status__in=ACTIVE, created_at__lt=now - timedelta(days=1)
                                 ).update(status="failed", completed_at=now)
    removed = EnrichmentCache.objects.filter(workspace_id=ws.id, expires_at__lt=now).delete()[0]
    return removed + EnrichmentEstimate.objects.filter(workspace_id=ws.id, expires_at__lt=now).delete()[0]


def export_tables(ws):
    """This module's part of the workspace data export (no secrets)."""
    from shared.export import rows

    from . import models as m
    return {
        "enrichment_runs": rows(m.EnrichmentRun, ws, "created_by status fields lead_ids actual_cost processed total started_at completed_at"),
        "enrichment_results": rows(m.EnrichmentResult, ws, "run lead provider result status cost"),
    }
