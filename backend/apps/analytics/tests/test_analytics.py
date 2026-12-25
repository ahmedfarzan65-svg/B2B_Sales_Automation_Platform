"""FR-ANA-01..06."""
from datetime import datetime, timezone as tz

import pytest
from django.core import mail

from apps.analytics import services
from apps.campaigns import services as campaigns
from apps.sending import services as sending

TOTALS = {"scheduled": 0, "sent": 10, "delivered": 9, "opened": 5, "clicked": 1, "replied": 2, "bounced": 1,
          "unsubscribed": 0, "complaints": 0}


@pytest.fixture(autouse=True)
def sent_mail(monkeypatch):
    """Fixed campaign numbers; the queries themselves belong to the sending module's tests."""
    monkeypatch.setattr(sending, "metrics", lambda ws, **kw: dict(TOTALS))
    monkeypatch.setattr(campaigns, "list_summaries", lambda ws: [
        {"id": "c1", "name": "=evil()", "status": "running", "sent": 10, "replied": 2, "bounced": 1}])


def add_leads(actor):
    from apps.companies.services import upsert
    from apps.leads.services import create, set_status
    with actor.ctx():
        for i, status in enumerate(("new", "contacted", "replied", "won")):
            company = upsert(actor.workspace, {"name": f"Co {i}"})[0]
            lead, _ = create(actor.workspace, company=company)
            set_status(actor.workspace, lead.id, status)


def test_campaign_funnel_overview_breakdowns(owner):
    add_leads(owner)
    data = owner.get("analytics/campaigns").json()["data"]
    assert data["totals"]["sent"] == 10 and data["rates"]["replied"] == 20.0
    stages = owner.get("analytics/funnel").json()["data"]["stages"]
    # A lead marked won has reached the deal stage, even without a deal record.
    assert [s["count"] for s in stages] == [4, 3, 2, 1, 1] and stages[1]["conversion"] == 75.0
    ribbon = owner.get("analytics/overview").json()["data"]["ribbon"]
    assert [r["key"] for r in ribbon] == ["icps", "leads", "verified", "contacted", "replied", "deals"]
    for by in services.DIMENSIONS:
        assert owner.get("analytics/breakdowns", by=by).status_code == 200
    assert owner.get("analytics/breakdowns", by="password").status_code == 400
    assert owner.get("analytics/campaigns", days=9999).status_code == 400


def test_csv_export_is_injection_safe_and_permissioned(owner, viewer, outsider):
    res = owner.get("analytics/export", report="campaigns")
    assert res.status_code == 200 and res["Content-Type"].startswith("text/csv")
    assert "'=evil()" in res.content.decode()
    assert viewer.get("analytics/export").status_code == 403
    assert viewer.get("analytics/funnel").status_code == 200
    assert outsider.client.get(outsider.url("analytics/funnel", owner.workspace)).status_code == 404


def test_dashboard_is_per_user(owner, viewer):
    body = {"widgets": [{"id": "funnel", "size": "large"}, {"id": "ribbon", "hidden": True}]}
    res = viewer.client.put(viewer.url("analytics/dashboard"), body, format="json")
    assert [w["id"] for w in res.json()["data"]["widgets"]][:2] == ["funnel", "ribbon"]
    assert owner.get("analytics/dashboard").json()["data"]["widgets"][0]["id"] == "ribbon"
    bad = owner.client.put(owner.url("analytics/dashboard"), {"widgets": [{"id": "x"}]}, format="json")
    assert bad.status_code == 400


def test_weekly_summary_once_per_week(owner):
    monday = datetime(2027, 1, 4, 9, 0, tzinfo=tz.utc)
    with owner.ctx():
        assert services.send_weekly_summary(owner.workspace, datetime(2027, 1, 5, 9, 0, tzinfo=tz.utc)) == 0
        assert services.send_weekly_summary(owner.workspace, monday) == 1
        assert services.send_weekly_summary(owner.workspace, monday) == 0
    assert "Weekly summary" in mail.outbox[-1].subject


def test_fisher_exact_matches_known_values():
    from apps.analytics.stats import fisher_two_sided
    assert round(fisher_two_sided(3, 4, 1, 4), 4) == 0.4857  # the tea-tasting table
    assert fisher_two_sided(5, 100, 5, 100) == pytest.approx(1.0)
    assert fisher_two_sided(30, 200, 5, 200) < 0.001
    assert fisher_two_sided(0, 40, 0, 40) == pytest.approx(1.0)


def test_experiments_report_significance_only_with_enough_data(owner, viewer, outsider, monkeypatch):
    def row(node, variant, sent, replied):
        return {"campaign_id": "c1", "campaign__name": "Spring", "node_id": node, "variant": variant,
                "n_sent": sent, "n_replied": replied}

    monkeypatch.setattr(sending, "variant_results", lambda ws: [
        row("n1", "A:manual", 200, 5), row("n1", "B:manual", 200, 30),
        row("n2", "A", 10, 1), row("n2", "B", 10, 4),
        row("n3", "manual", 500, 5)])
    tests = viewer.get("analytics/experiments").json()["data"]["tests"]
    assert [t["node_id"] for t in tests] == ["n1", "n2"]
    assert tests[0]["leader"] == "B" and tests[0]["conclusive"] is True
    assert tests[1]["comparisons"][0] == {"variant": "A", "p_value": None, "verdict": "not_enough_data"}
    assert outsider.client.get(outsider.url("analytics/experiments", owner.workspace)).status_code == 404


def test_unit_costs_from_recorded_spend(owner):
    from apps.billing.services import record_usage
    empty = owner.get("analytics/costs").json()["data"]
    assert empty["per"] == {"lead": None, "reply": None, "meeting": None}
    add_leads(owner)
    with owner.ctx():
        record_usage(owner.workspace, "enrichment_usd", 6, "enrichment", key="t1")
    data = owner.get("analytics/costs", other_cost=2, days=7).json()["data"]
    assert data["costs"]["total"] == 8.0 and data["counts"]["lead"] == 4 and data["per"]["lead"] == 2.0
    assert data["per"]["reply"] is None
    assert owner.get("analytics/costs", other_cost=-1).status_code == 400
