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
    assert [s["count"] for s in stages] == [4, 3, 2, 0, 1] and stages[1]["conversion"] == 75.0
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
