"""FR-ENR-01..11, FR-WS-08, S1 grid columns, RQ1/RQ2 reproducibility."""
from decimal import Decimal

import pytest
from django.core.management import call_command

from apps.enrichment import formula, providers, services, verification
from apps.enrichment.models import EnrichmentRun, ProviderCredential
from apps.enrichment.research import evaluate_enrichment, evaluate_ranking
from shared import outbox, safehttp
from shared.errors import Invalid

pytestmark = pytest.mark.django_db
FIELDS = ["verified_email", "phone", "job_title", "company_size"]


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setattr(verification, "has_mail_server", lambda domain: True)
    monkeypatch.setattr(providers, "extract_company_facts", lambda domain: {"description": "Crawled."})
    monkeypatch.setattr(services, "_sleep", lambda seconds: None)


def drain(actor, rounds=40):
    import apps.enrichment.handlers  # noqa: F401
    for _ in range(rounds):
        with actor.ctx():
            if not outbox.dispatch_pending(actor.workspace.id):
                return


def make_leads(actor, n=6):
    return [actor.post("leads", {"company": {"name": f"Co{i}", "domain": f"co{i}.example"},
                                 "contact": {"first_name": f"P{i}", "last_name": "Q"}}).json()["data"]["id"]
            for i in range(n)]


def estimate(actor, ids, **extra):
    r = actor.post("enrichment/estimate", {"lead_ids": ids, "fields": FIELDS, **extra})
    assert r.status_code == 200, r.json()
    return r.json()["data"]


def start(actor, est, **extra):
    return actor.post("enrichment/runs", {"estimate_id": est["estimate_id"], "confirm": True, **extra})


def used(actor):
    return {m["meter"]: m["used"] for m in actor.get("usage").json()["data"]["meters"]}["enrichment_usd"]


def test_waterfall_end_to_end_with_sandbox(owner):
    ids = make_leads(owner)
    est = estimate(owner, ids)
    assert est["lead_count"] == 6 and 0 < est["estimated_cost"] <= est["max_cost"] and est["cache_hits"] == 0
    assert all(p["sandbox"] for p in est["providers"] if p["unit_cost"] > 0)
    assert used(owner) == 0
    r = start(owner, est)
    assert r.status_code == 202 and r.json()["data"]["status"] == "queued"
    drain(owner)
    run = owner.get(f"enrichment/runs/{r.json()['data']['run_id']}").json()["data"]
    assert run["status"] == "completed" and run["processed"] == 6
    assert run["actual_cost"] > 0 and used(owner) == pytest.approx(run["actual_cost"])
    assert any(p["sandbox"] for p in run["provider_path"]) and run["average_quality_score"] > 0
    assert run["verified_emails"] > 0 and run["cost_per_verified_email"] > 0
    results = owner.get(f"enrichment/runs/{run['id']}/results").json()["data"]
    assert sum(x["cost"] for x in results) == pytest.approx(run["actual_cost"])
    contact = next(x["contact"] for x in owner.get("leads").json()["data"] if x["contact"]["email"])
    assert contact["email"].endswith(".example") and contact["email_status"] == "valid"
    prov = owner.get(f"contacts/{contact['id']}").json()["data"]["provenance"]
    assert any(p["sandbox"] for p in prov)
    stats = owner.get("enrichment/stats").json()["data"]
    assert stats["verified"] > 0 and stats["field_coverage"]["verified_email"] > 0 and stats["by_provider"]


def test_cache_makes_the_second_lookup_free(owner):
    ids = make_leads(owner, 3)
    start(owner, estimate(owner, ids, providers=["apollo"]))
    drain(owner)
    spent = used(owner)
    est = estimate(owner, ids, providers=["apollo"])
    assert est["cache_hits"] == 3 and est["estimated_cost"] == 0
    start(owner, est)
    drain(owner)
    assert used(owner) == spent


def test_budget_cap_stops_run_and_notifies(owner):
    ids = make_leads(owner)
    est = estimate(owner, ids, max_spend="0.05", provider_mode="fixed")
    r = start(owner, est)
    drain(owner)
    run = owner.get(f"enrichment/runs/{r.json()['data']['run_id']}").json()["data"]
    assert run["status"] == "budget_stopped" and 0 < run["actual_cost"] <= 0.05 and run["processed"] < 6
    titles = [n["title"] for n in owner.get("notifications").json()["data"]["items"]]
    assert "Enrichment stopped at the budget cap" in titles


def test_workspace_cap_and_reservation(owner):
    from apps.billing.services import record_usage
    ids = make_leads(owner, 2)
    first = start(owner, estimate(owner, ids, max_spend="10")).json()["data"]
    assert first["budget_cap"] == 10
    second = start(owner, estimate(owner, ids))  # everything is reserved by the queued run
    assert second.status_code == 422 and second.json()["error"]["code"] == "cap_reached"
    owner.post(f"enrichment/runs/{first['run_id']}/cancel")
    with owner.ctx():
        record_usage(owner.workspace, "enrichment_usd", Decimal("9.99"), "test", "x")
    assert start(owner, estimate(owner, ids)).status_code == 422


def test_cancel_and_confirm(owner):
    est = estimate(owner, make_leads(owner, 2))
    assert owner.post("enrichment/runs", {"estimate_id": est["estimate_id"], "confirm": False}).status_code == 400
    run = start(owner, est).json()["data"]["run_id"]
    assert owner.post(f"enrichment/runs/{run}/cancel").json()["data"]["status"] == "cancelled"
    drain(owner)
    assert used(owner) == 0
    assert owner.post(f"enrichment/runs/{run}/cancel").status_code == 422
    assert start(owner, est).status_code == 404  # an estimate runs once


def test_long_run_is_chunked(owner):
    ids = make_leads(owner, services.CHUNK + 3)
    run = start(owner, estimate(owner, ids)).json()["data"]["run_id"]
    drain(owner)
    assert owner.get(f"enrichment/runs/{run}").json()["data"]["processed"] == len(ids)


def test_retries_then_records_error_without_charging(owner, monkeypatch):
    calls = []

    def flaky(self, subject):
        calls.append(1)
        raise providers.RetryableError("HTTP 503")
    monkeypatch.setattr(providers.Sandbox, "lookup", flaky)
    run = start(owner, estimate(owner, make_leads(owner, 1), providers=["apollo"])).json()["data"]["run_id"]
    drain(owner)
    body = owner.get(f"enrichment/runs/{run}").json()["data"]
    assert len(calls) == services.RETRIES and body["status"] == "partial" and body["errors"] == 1
    assert body["actual_cost"] == 0 and used(owner) == 0


def test_suppressed_contacts_are_not_enriched(owner):
    from apps.compliance.services import suppress
    lead = owner.post("leads", {"contact": {"email": "no@co.example"}}).json()["data"]["id"]
    with owner.ctx():
        suppress(owner.workspace, "no@co.example", "unsubscribe")
    start(owner, estimate(owner, [lead]))
    drain(owner)
    assert used(owner) == 0


def test_provider_order_learns_and_random_is_seeded(owner):
    from apps.enrichment import ordering
    stats = {("pdl", "phone"): (100, 5), ("apollo", "phone"): (100, 90)}
    args = (["pdl", "apollo", "hunter"], ["phone"], stats, providers.PRICES, providers.SUPPORTS)
    assert ordering.base_order(args[0], "fixed", *args[1:]) == ["pdl", "apollo", "hunter"]
    assert ordering.base_order(args[0], "hit_rate_per_cost", *args[1:])[-1] == "pdl"
    assert ordering.order_for("x", "random", args[0], 3) == ordering.order_for("x", "random", args[0], 3)


def test_real_adapters_map_vendor_responses(monkeypatch):
    responses = {
        "apollo": {"person": {"email": "a@x.io", "email_status": "verified", "title": "CTO",
                              "organization": {"estimated_num_employees": 9}}},
        "hunter": {"data": {"email": "a@x.io", "score": 90, "verification": {"status": "accept_all"}}},
        "pdl": {"likelihood": 8, "data": {"work_email": "a@x.io", "job_title": "CTO", "mobile_phone": True}},
    }
    monkeypatch.setattr(providers, "_http", lambda method, url, **kw: responses[
        next(k for k in responses if k in url or (k == "pdl" and "peopledatalabs" in url))])
    subject = {"first_name": "A", "last_name": "B", "domain": "x.io", "email": "", "company_name": "X",
               "linkedin_url": ""}
    apollo = providers.build("apollo", "key").lookup(subject)
    assert apollo.fields["company_size"] == 9 and apollo.email_status == "valid"
    assert providers.build("hunter", "key").lookup(subject).email_status == "risky"
    pdl = providers.build("pdl", "key").lookup(subject)
    assert pdl.fields == {"verified_email": "a@x.io", "job_title": "CTO"}
    assert providers.build("apollo", None).name == "apollo-sandbox"


def test_http_errors_are_classified(monkeypatch):
    class Res:
        def __init__(self, status):
            self.status_code, self.headers = status, {"retry-after": "7"}
    monkeypatch.setattr(providers.requests, "request", lambda *a, **k: Res(429))
    with pytest.raises(providers.RetryableError) as info:
        providers._http("GET", "https://api.hunter.io/x")
    assert info.value.retry_after == 7
    monkeypatch.setattr(providers.requests, "request", lambda *a, **k: Res(401))
    with pytest.raises(providers.ProviderError):
        providers._http("GET", "https://api.hunter.io/x")


@pytest.mark.parametrize("email,status", [("a@acme.com", "valid"), ("info@acme.com", "risky"),
                                          ("x@mailinator.com", "risky"), ("bad@@x", "invalid"),
                                          ("a@b.invalid", "invalid")])
def test_verification_statuses(email, status):
    assert verification.verify_email(email)[0] == status


def test_verification_dns_failures(monkeypatch):
    for answer, status in ((False, "invalid"), (None, "unknown")):
        monkeypatch.setattr(verification, "has_mail_server", lambda d, a=answer: a)
        assert verification.verify_email("a@acme.com")[0] == status


def test_credentials_are_write_only(owner, member, outsider):
    secret = "pdl-secret-key-123456"
    assert member.post("provider-credentials", {"provider": "pdl", "secret": secret}).status_code == 403
    r = owner.post("provider-credentials", {"provider": "pdl", "secret": secret})
    assert r.status_code == 201 and r.json()["data"]["masked"] == "****3456" and secret not in r.content.decode()
    assert secret not in owner.get("provider-credentials").content.decode()
    owner.post("provider-credentials", {"provider": "pdl", "secret": secret + "7"})  # rotation
    assert len(owner.get("provider-credentials").json()["data"]) == 1
    with owner.ctx():
        assert services.get_credential(owner.workspace, "pdl")[0] == secret + "7"
        assert secret.encode() not in bytes(ProviderCredential.objects.get().encrypted_secret)
    with outsider.ctx():
        assert services.get_credential(outsider.workspace, "pdl") is None
    assert outsider.delete(f"provider-credentials/{r.json()['data']['id']}").status_code == 404
    bad = owner.post("provider-credentials", {"provider": "twilio", "secret": secret, "config": {"token": "x"}})
    assert bad.status_code == 400
    providers_ = owner.get("enrichment/providers").json()["data"]["providers"]
    assert not next(p for p in providers_ if p["provider"] == "pdl")["sandbox"]


def test_run_roles_and_cross_tenant(owner, viewer, outsider):
    ids = make_leads(owner, 1)
    assert viewer.post("enrichment/estimate", {"lead_ids": ids, "fields": FIELDS}).status_code == 403
    est = estimate(owner, ids)
    assert outsider.post("enrichment/estimate", {"lead_ids": ids, "fields": FIELDS}).status_code == 404
    assert start(outsider, est).status_code == 404
    run = start(owner, est).json()["data"]["run_id"]
    assert viewer.get(f"enrichment/runs/{run}").status_code == 200
    for path in (f"enrichment/runs/{run}", f"enrichment/runs/{run}/results"):
        assert outsider.get(path).status_code == 404
    assert outsider.post(f"enrichment/runs/{run}/cancel").status_code == 404
    assert outsider.get("enrichment/runs").json()["data"] == []
    with outsider.ctx():
        assert EnrichmentRun.objects.count() == 0


@pytest.mark.parametrize("source,expected", [
    ("upper(first_name)", "ADA"), ("concat(first_name, ' @ ', company_name)", "Ada @ Acme"),
    ("if_(employee_count > 100, 'big', 'small')", "small"), ("employee_count * 2 + 1", 101),
    ("'vp' in lower(job_title)", True), ("split(email, '@', 1)", "acme.example"),
    ("coalesce(phone, 'none')", "none")])
def test_formula(source, expected):
    context = {"first_name": "Ada", "company_name": "Acme", "employee_count": 50, "job_title": "VP Sales",
               "email": "ada@acme.example", "phone": ""}
    assert formula.evaluate(source, context) == expected


@pytest.mark.parametrize("source", ["__import__('os')", "().__class__", "open('x')", "a.b", "a[0]",
                                    "2 ** 999999", "lambda: 1", "[x for x in a]", "f'{a}'", "a" * 600])
def test_formula_rejects_code(source):
    with pytest.raises(Invalid):
        formula.compile_formula(source)


def test_formula_limits():
    for source in ("'x' * 1000000", "999999999999999 * 999999999999999", "1 / 0"):
        with pytest.raises(formula.FormulaError):
            formula.evaluate(source, {})


def test_columns_and_grid(owner, member, viewer, outsider, monkeypatch):
    ids = make_leads(owner, 2)

    def column(actor, kind, config):
        return actor.post("enrichment/columns", {"name": kind, "kind": kind, "config": config})
    assert column(viewer, "formula", {"expression": "1"}).status_code == 403
    assert column(member, "http", {"url": "https://api.test.example/x"}).status_code == 403
    assert column(owner, "http", {"url": "https://{company_domain}/x"}).status_code == 400
    assert column(owner, "formula", {"expression": "nope"}).status_code == 400
    made = {kind: column(owner, kind, cfg).json()["data"]["id"] for kind, cfg in (
        ("formula", {"expression": "upper(first_name)"}), ("lookup", {"entity": "company", "field": "name"}),
        ("ai", {"prompt": "Opening line for {first_name}"}),
        ("http", {"url": "https://api.test.example/v1?d={company_domain}", "json_path": "data.0.name"}))}
    urls = []
    monkeypatch.setattr(safehttp, "request", lambda method, url, **kw: urls.append(url) or (
        200, {}, b'{"data":[{"name":"ok"}]}', url))
    for column_id in made.values():
        r = owner.post(f"enrichment/columns/{column_id}/run", {"lead_ids": ids})
        assert r.json()["data"] == {"status": "completed", "processed": 2, "errors": 0}, r.json()
    assert member.post(f"enrichment/columns/{made['http']}/run", {"lead_ids": ids}).status_code == 403
    rows = owner.get("enrichment/grid").json()["data"]
    values = rows[0]["columns"]
    assert values[made["formula"]]["value"].startswith("P") and values[made["http"]]["value"] == "ok"
    assert values[made["lookup"]]["value"].startswith("Co") and "Opening line for P" in values[made["ai"]]["value"]
    assert urls[0].startswith("https://api.test.example/v1?d=co")
    assert outsider.post(f"enrichment/columns/{made['formula']}/run", {"lead_ids": ids}).status_code == 404
    assert outsider.delete(f"enrichment/columns/{made['formula']}").status_code == 404
    assert outsider.get("enrichment/grid").json()["data"] == []
    assert owner.delete(f"enrichment/columns/{made['formula']}").status_code == 204


def test_research_command_covers_all_four_questions(db):
    """NFR-DEP-02: the same seed gives the same report."""
    import io
    import json as jsonlib

    from django.core.management import call_command

    runs = []
    for _ in range(2):
        out = io.StringIO()
        call_command("evaluate_research", "--seed", "3", "--candidates", "40", "--records", "200", stdout=out)
        runs.append(jsonlib.loads(out.getvalue()))
    assert runs[0] == runs[1]
    assert {"rq1_icp_ranking", "rq2_enrichment_order", "rq3_lead_scoring", "rq4_reply_classification"} <= set(runs[0])


def test_research_is_reproducible_and_beats_random(tmp_path):
    assert evaluate_ranking() == evaluate_ranking()
    ranking = evaluate_ranking()
    assert ranking["rules"]["ndcg@25"] > ranking["embedding"]["ndcg@25"] > ranking["random"]["ndcg@25"]
    orders = evaluate_enrichment()
    assert orders == evaluate_enrichment()
    assert (orders["hit_rate_per_cost"]["cost_per_verified_email"]
            < orders["random"]["cost_per_verified_email"] < orders["fixed"]["cost_per_verified_email"])
    out = tmp_path / "r.json"
    call_command("evaluate_research", output=str(out), records=300, candidates=50)
    assert "rq2_enrichment_order" in out.read_text(encoding="utf-8")


def test_budget_stop_keeps_the_ledger_of_calls_already_paid(owner, monkeypatch):
    monkeypatch.setattr(providers.Sandbox, "lookup", lambda self, subject: providers.Lookup())
    run = start(owner, estimate(owner, make_leads(owner, 1), provider_mode="fixed", max_spend="0.05")
                ).json()["data"]["run_id"]
    drain(owner)
    body = owner.get(f"enrichment/runs/{run}").json()["data"]
    # apollo (0.03) and hunter (0.02) were paid before pdl (0.10) exceeded the cap
    assert body["status"] == "budget_stopped" and body["actual_cost"] == pytest.approx(0.05)
    assert used(owner) == pytest.approx(0.05)


def test_large_column_run_is_queued(owner):
    ids = make_leads(owner, 12)
    column = owner.post("enrichment/columns", {"name": "o", "kind": "ai", "config": {"prompt": "Hi"}}
                        ).json()["data"]["id"]
    r = owner.post(f"enrichment/columns/{column}/run", {"lead_ids": ids})
    assert r.status_code == 202 and r.json()["data"]["status"] == "queued"
    drain(owner)
    assert all(x["columns"][column] for x in owner.get("enrichment/grid").json()["data"])


def test_stuck_runs_release_their_budget(owner):
    from datetime import timedelta

    from django.utils import timezone
    run = start(owner, estimate(owner, make_leads(owner, 1))).json()["data"]["run_id"]
    with owner.ctx():
        EnrichmentRun.objects.filter(id=run).update(created_at=timezone.now() - timedelta(days=2))
        services.purge_expired(owner.workspace)
    assert owner.get(f"enrichment/runs/{run}").json()["data"]["status"] == "failed"
