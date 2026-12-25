"""FR-BIL-01..04."""
from apps.billing import services


def test_usage_and_caps(owner):
    with owner.ctx():
        services.record_usage(owner.workspace, "emails", 150, "test", "1")
        services.record_usage(owner.workspace, "emails", 150, "test", "1")  # idempotent
    data = owner.get("plans/usage").json()["data"]
    emails = next(m for m in data["meters"] if m["meter"] == "emails")
    assert data["plan"] == "free" and emails["used"] == 150 and emails["percent"] == 10.0
    assert len(owner.client.get("/api/v1/plans").json()["data"]) == 3


def test_sandbox_checkout_is_idempotent_and_changes_plan(owner):
    body = {"plan_code": "growth", "idempotency_key": "abc"}
    first = owner.post("checkout/sandbox", body).json()["data"]
    again = owner.post("checkout/sandbox", body).json()["data"]
    assert first["id"] == again["id"] and first["sandbox"] is True
    assert owner.post("checkout/sandbox", {"plan_code": "scale", "idempotency_key": "abc"}).status_code == 409
    assert owner.post(f"checkout/sandbox/{first['id']}/complete").json()["data"]["status"] == "completed"
    assert owner.post(f"checkout/sandbox/{first['id']}/complete").status_code == 200
    assert owner.get("plans/usage").json()["data"]["plan"] == "growth"


def test_downgrade_blocked_by_seats(owner, make_actor):
    sid = owner.post("checkout/sandbox", {"plan_code": "growth"}).json()["data"]["id"]
    owner.post(f"checkout/sandbox/{sid}/complete")
    for i in range(5):
        make_actor(f"extra{i}", workspace=owner.workspace, role="member")
    down = owner.post("checkout/sandbox", {"plan_code": "free"}).json()["data"]["id"]
    assert owner.post(f"checkout/sandbox/{down}/complete").status_code == 422


def test_roles_and_tenancy(owner, member, viewer, outsider):
    assert member.post("checkout/sandbox", {"plan_code": "growth"}).status_code == 403
    assert viewer.get("plans/usage").status_code == 200
    sid = owner.post("checkout/sandbox", {"plan_code": "growth"}).json()["data"]["id"]
    assert outsider.post(f"checkout/sandbox/{sid}/complete").status_code == 404
    assert outsider.client.get(outsider.url("plans/usage", owner.workspace)).status_code == 404
