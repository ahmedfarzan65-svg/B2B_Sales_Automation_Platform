"""FR-INT-01..06."""
import hashlib
import hmac
import uuid

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.crm.tests.helpers import make_company, make_contact
from apps.integrations import services
from apps.integrations.models import WebhookDelivery
from shared import safehttp

@pytest.fixture
def net(monkeypatch):
    sent, state = [], {"status": 200}
    monkeypatch.setattr(safehttp, "validate_url", lambda url: (None, 443, "93.184.216.34"))

    def fake(method, url, *, body=None, headers=None, **kw):
        sent.append((method, url, body, headers))
        return state["status"], {}, b'{"id": "77"}', url

    monkeypatch.setattr(safehttp, "request", fake)
    return sent, state


def make_key(actor, scopes, **extra):
    res = actor.post("api-keys", {"label": "ci", "scopes": scopes, **extra})
    assert res.status_code == 201, res.json()
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.json()['data']['key']}")
    return client, res.json()["data"]


def test_key_scope_workspace_and_revocation(owner, make_actor):
    client, data = make_key(owner, ["crm.read"])
    assert client.get(owner.url("tasks")).status_code == 200
    assert client.post(owner.url("tasks"), {}, format="json").status_code == 403
    other = make_actor("second")
    assert client.get(f"/api/v1/workspaces/{other.workspace.id}/tasks").status_code == 401
    assert client.get("/api/v1/workspaces").status_code == 401
    assert client.get(owner.url("api-keys")).status_code == 403
    assert "key" not in owner.get("api-keys").json()["data"][0]
    assert owner.delete(f"api-keys/{data['id']}").status_code == 204
    assert client.get(owner.url("tasks")).status_code == 401


def test_key_rate_limit_and_rotation(owner):
    client, data = make_key(owner, ["crm.read"], rate_limit_per_minute=2)
    codes = [client.get(owner.url("tasks")).status_code for _ in range(3)]
    assert codes == [200, 200, 429]
    assert client.get(owner.url("tasks"))["Retry-After"]
    rotated = owner.post(f"api-keys/{data['id']}/rotate").json()["data"]
    assert rotated["key"] and rotated["id"] != data["id"]


def test_key_grants_bounded_by_role(owner, member, make_actor):
    assert member.post("api-keys", {"label": "x", "scopes": ["crm.read"]}).status_code == 403
    for scope in ("strategist.approve", "billing.manage", "members.manage", "nope"):
        assert owner.post("api-keys", {"label": "x", "scopes": [scope]}).status_code == 400


def test_webhook_signed_retried_and_deduplicated(owner, net):
    sent, state = net
    created = owner.post("webhooks", {"url": "https://hooks.example.com/x",
                                      "event_types": ["deal.stage_changed"]}).json()["data"]
    event_id = uuid.uuid4()
    with owner.ctx():
        assert services.queue_event(owner.workspace.id, "deal.stage_changed", event_id, {"deal_id": "d"}) == 1
        assert services.queue_event(owner.workspace.id, "deal.stage_changed", event_id, {"deal_id": "d"}) == 0
        state["status"] = 500
        services.deliver_due(owner.workspace)
        row = WebhookDelivery.objects.get()
        assert row.status == "pending" and row.attempts == 1 and row.next_attempt_at > timezone.now()
        _, _, body, headers = sent[-1]
        expected = hmac.new(created["secret"].encode(), f"{headers['X-PF-Timestamp']}.".encode() + body,
                            hashlib.sha256).hexdigest()
        assert headers["X-PF-Signature"] == f"sha256={expected}"
        for _ in range(services.MAX_ATTEMPTS):
            WebhookDelivery.objects.update(next_attempt_at=timezone.now())
            services.deliver_due(owner.workspace)
        assert WebhookDelivery.objects.get().status == "failed"
    delivery = owner.get(f"webhooks/{created['id']}/deliveries").json()["data"][0]
    assert owner.post(f"webhook-deliveries/{delivery['id']}/redeliver").status_code == 202
    state["status"] = 200
    with owner.ctx():
        services.deliver_due(owner.workspace)
        assert WebhookDelivery.objects.get().status == "delivered"
    assert owner.post("webhook-endpoints/test", {"endpoint_id": created["id"]}).json()["data"]["delivered"]


@pytest.mark.parametrize("url", ["http://127.0.0.1/x", "http://10.0.0.5/", "http://169.254.169.254/latest",
                                 "http://localhost/", "https://example.com:8443/", "file:///etc/passwd"])
def test_webhook_ssrf_blocked(owner, url):
    assert owner.post("webhooks", {"url": url, "event_types": ["lead.created"]}).status_code == 400


def test_rest_hooks_sample_and_tenancy(owner, outsider, net):
    hook = owner.post("hooks", {"target_url": "https://n8n.example.com/h", "event": "lead.created"}).json()["data"]
    assert owner.get("hooks/sample/lead.created").json()["data"][0]["type"] == "lead.created"
    assert outsider.delete(f"hooks/{hook['id']}").status_code == 404
    assert outsider.client.get(outsider.url("webhooks", owner.workspace)).status_code == 404
    assert outsider.get(f"webhooks/{hook['id']}/deliveries").status_code == 404
    assert owner.delete(f"hooks/{hook['id']}").status_code == 204


def test_hubspot_sandbox_sync_is_idempotent(owner):
    from apps.crm import services as crm
    company = make_company(owner)
    contact = make_contact(owner, company)
    with owner.ctx():
        deal = crm.create_deal(owner.workspace, company_id=company.id, name="D", value=5,
                               contact_ids=[contact.id])
    for _ in range(2):
        out = owner.post("integrations/hubspot").json()["data"]
        assert out["mode"] == "sandbox" and out["deals"] == 1 and out["contacts"] == 1 and not out["errors"]
    with owner.ctx():
        assert crm.timeline(owner.workspace, "deal", deal.id).filter(activity_type="hubspot_sync").count() == 1
    assert owner.get("integrations/hubspot").json()["data"]["last_sync"]["deals"] == 1


def test_openapi_documents_api_key(owner):
    res = APIClient().get("/api/v1/openapi.json", HTTP_ACCEPT="application/vnd.oai.openapi+json")
    assert res.status_code == 200
    text = res.content.decode()
    assert "ApiKey" in text and "/api-keys" in text and "/deals" in text


def test_mcp_server_is_read_only_scoped_and_key_only(owner, make_actor):
    import json
    company = make_company(owner)
    contact = make_contact(owner, company)
    with owner.ctx():
        from apps.leads.services import create
        create(owner.workspace, contact=contact)
    client, _ = make_key(owner, ["workspace.read", "leads.read"])
    url = owner.url("mcp")

    def rpc(method, params=None, **extra):
        return client.post(url, {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}, **extra},
                           format="json", HTTP_ACCEPT="application/json, text/event-stream")

    assert rpc("initialize").json()["result"]["capabilities"] == {"tools": {}}
    assert [t["name"] for t in rpc("tools/list").json()["result"]["tools"]] == ["search_leads"]
    result = rpc("tools/call", {"name": "search_leads", "arguments": {"limit": 5}}).json()["result"]
    assert json.loads(result["content"][0]["text"])[0]["email"] == contact.email
    assert rpc("tools/call", {"name": "list_campaigns"}).json()["error"]["code"] == -32602  # no scope
    assert rpc("resources/list").json()["error"]["code"] == -32601
    note = client.post(url, {"jsonrpc": "2.0", "method": "notifications/initialized"}, format="json")
    assert note.status_code == 202
    assert client.post(url, [1], format="json").status_code == 400
    assert owner.post("mcp", {"jsonrpc": "2.0", "id": 1, "method": "ping"}).status_code == 403  # session
    other = make_actor("second")
    assert client.post(other.url("mcp"), {}, format="json").status_code == 401
