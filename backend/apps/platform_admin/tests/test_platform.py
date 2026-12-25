"""FR-ADM-01..06, NFR-OBS-02."""
import pytest
from django.core.management import call_command

from apps.platform_admin.services import alert, feature_enabled, is_staff, kill_switch_active
from shared.models import OutboxEvent


@pytest.fixture
def staff(make_actor):
    actor = make_actor("sam")
    call_command("make_staff", actor.user.email)
    actor.user.refresh_from_db()
    return actor


def api(actor, method, path, data=None):
    return getattr(actor.client, method)(f"/api/v1/platform/{path}", data, format="json")


def test_staff_only(owner, staff):
    assert is_staff(staff.user) and not is_staff(owner.user)
    for path in ("workspaces", "health", "kill-switch", "failed-jobs", "alerts", "abuse-flags", "feature-flags", "me"):
        assert api(owner, "get", path).status_code == 404, path
        assert api(staff, "get", path).status_code == 200, path
    call_command("make_staff", staff.user.email, "--role", "operator")
    staff.user.refresh_from_db()
    staff.client.force_login(staff.user)
    assert api(staff, "post", "kill-switch", {"active": True, "reason": "x"}).status_code == 403


def test_api_key_cannot_reach_console(staff):
    from rest_framework.test import APIClient
    key = staff.post("api-keys", {"label": "k", "scopes": ["crm.read"]}).json()["data"]["key"]
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {key}")
    assert client.get("/api/v1/platform/workspaces").status_code == 401


def test_workspaces_usage_suspend(owner, staff):
    rows = api(staff, "get", "workspaces").json()["data"]
    assert {r["name"] for r in rows} >= {"olivia workspace", "sam workspace"} and rows[0]["usage"]
    base = f"workspaces/{owner.workspace.id}"
    assert api(staff, "post", f"{base}/suspend", {"reason": "abuse"}).json()["data"]["status"] == "suspended"
    assert api(staff, "post", f"{base}/suspend", {"reason": "abuse"}).status_code == 409
    assert owner.get("tasks").status_code == 200
    assert owner.post("tasks", {"title": "x", "due_at": "2027-01-01T00:00:00Z"}).status_code == 403
    assert api(staff, "post", f"{base}/reactivate", {"reason": "cleared"}).json()["data"]["status"] == "active"
    assert api(staff, "get", base).json()["data"]["members"] == 1


def test_flags_and_kill_switch(owner, staff):
    body = {"workspace_id": str(owner.workspace.id), "key": "strategist", "enabled": False}
    assert feature_enabled(owner.workspace, "strategist")
    assert api(staff, "patch", "feature-flags", body).status_code == 200
    assert not feature_enabled(owner.workspace, "strategist")
    assert owner.post("strategist/runs", {"goal": "x"}).status_code == 422
    assert api(staff, "post", "kill-switch", {"active": True}).status_code == 400
    assert api(staff, "post", "kill-switch", {"active": True, "reason": "incident"}).json()["data"]["active"]
    assert kill_switch_active()


def test_failed_jobs_health_retry_and_alerts(owner, staff):
    with owner.ctx():
        event = OutboxEvent.objects.create(workspace=owner.workspace, event_type="lead.created",
                                           aggregate_type="Lead", aggregate_id=owner.workspace.id,
                                           attempts=6, last_error="boom", failed_at="2027-01-01T00:00:00Z")
    alert(owner.workspace.id, "sending", "SMTP refused")
    health = api(staff, "get", "health").json()["data"]
    assert health["queues"]["outbox_failed"] == 1 and health["providers"]["sending"]["open_alerts"] == 1
    (job,) = api(staff, "get", "failed-jobs").json()["data"]
    body = {"kind": "outbox", "workspace_id": str(owner.workspace.id)}
    assert api(staff, "post", f"failed-jobs/{event.id}/retry", body).status_code == 202
    assert api(staff, "post", f"failed-jobs/{event.id}/retry", body).status_code == 404
    (row,) = api(staff, "get", "alerts").json()["data"]
    assert api(staff, "post", f"alerts/{row['id']}/resolve").status_code == 200
    assert api(staff, "get", "alerts").json()["data"] == []


def test_abuse_flags(owner, staff):
    from django.apps import apps
    with owner.ctx():
        flag = apps.get_model("compliance", "AbuseFlag").objects.create(workspace=owner.workspace,
                                                                         kind="bought_list")
    assert api(staff, "get", "abuse-flags").json()["data"][0]["kind"] == "bought_list"
    res = api(staff, "patch", f"abuse-flags/{flag.id}", {"workspace_id": str(owner.workspace.id),
                                                         "status": "cleared"})
    assert res.status_code == 200 and api(staff, "get", "abuse-flags").json()["data"] == []
