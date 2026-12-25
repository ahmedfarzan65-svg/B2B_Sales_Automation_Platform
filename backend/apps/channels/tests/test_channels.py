"""FR-CHN-01..08."""
import base64
import hashlib
import hmac

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.channels import services
from apps.channels.models import SMSMessage
from apps.sending.tests import factory

pytestmark = pytest.mark.django_db


@pytest.fixture
def person(owner):
    with owner.ctx():
        ws = factory.ready_workspace(owner.workspace)
        ws.timezone = "UTC"
        ws.save()
        return factory.contact(ws, phone="+447700900123")


def noon():
    return factory.noon()


def test_sms_requires_consent_and_respects_quiet_hours(owner, person):
    body = {"contact_id": str(person.id), "body": "Hello", "idempotency_key": "a"}
    refused = owner.post("sms/send", body)
    assert refused.status_code == 422 and refused.json()["error"]["code"] == "no_sms_consent"
    assert owner.post(f"contacts/{person.id}/consent", {"channel": "sms", "status": "granted"}).status_code == 400
    assert owner.post(f"contacts/{person.id}/consent",
                      {"channel": "sms", "status": "granted", "source": "web form"}).status_code == 200
    assert owner.post("sms/send", body).status_code == 202
    assert owner.post("sms/send", body).status_code == 202
    ws = owner.workspace
    with owner.ctx():
        sms = SMSMessage.objects.get()
        SMSMessage.objects.update(send_after=noon().replace(hour=1))
        assert services.deliver(ws.id, sms.id, noon().replace(hour=2)) is None
        sms.refresh_from_db()
        assert sms.status == "queued" and sms.block_reason == "quiet_hours" and sms.send_after.hour == 9
        SMSMessage.objects.update(send_after=noon().replace(hour=1))
        assert services.deliver(ws.id, sms.id, noon()) == "sent"
        assert services.deliver(ws.id, sms.id, noon()) is None
    log = owner.get(f"contacts/{person.id}/channel-log").json()["data"]
    assert log[0]["channel"] == "sms"


def test_stop_webhook_is_signed_and_immediate(owner, person, monkeypatch, settings):
    ws = owner.workspace
    monkeypatch.setattr("apps.enrichment.services.get_credential", lambda w, p: ("tok", {"account_sid": "AC1"}))
    with owner.ctx():
        services.set_consent(ws, person, "sms", "granted", "form")
        queued = services.queue_sms(ws, person, "x", key="q1")
    path = f"/api/v1/public/twilio/{ws.id}/inbound"
    params = {"From": person.phone, "Body": "STOP", "MessageSid": "SM1"}
    data = f"{settings.PUBLIC_BASE_URL}{path}" + "".join(f"{k}{params[k]}" for k in sorted(params))
    signature = base64.b64encode(hmac.new(b"tok", data.encode(), hashlib.sha1).digest()).decode()
    anon = APIClient()
    from urllib.parse import urlencode
    form = urlencode(params)
    kind = "application/x-www-form-urlencoded"
    assert anon.post(path, form, content_type=kind, HTTP_X_TWILIO_SIGNATURE="bad").status_code == 403
    assert anon.post(path, form, content_type=kind, HTTP_X_TWILIO_SIGNATURE=signature).status_code == 200
    with owner.ctx():
        assert not services.has_consent(ws.id, person.id, "sms")
        queued.refresh_from_db()
        assert queued.status == "blocked"


def test_manual_tasks_notes_and_isolation(owner, outsider, viewer, person):
    res = owner.post("channel-tasks", {"contact_id": str(person.id), "channel": "linkedin", "title": "Connect"})
    assert res.status_code == 201, res.json()
    assert owner.post("channel-tasks/notes", {"contact_id": str(person.id), "channel": "call",
                                              "note": "Spoke"}).status_code == 201
    assert outsider.get(f"contacts/{person.id}/consent").status_code == 404
    assert outsider.post(f"contacts/{person.id}/consent",
                         {"channel": "sms", "status": "granted", "source": "x"}).status_code == 404
    assert viewer.post("channel-tasks", {"contact_id": str(person.id), "channel": "call",
                                         "title": "t"}).status_code == 403
    assert [c["status"] for c in viewer.get(f"contacts/{person.id}/consent").json()["data"]] == ["unknown"] * 4


def test_workspace_consent_register_filters_and_is_isolated(owner, outsider, viewer, person):
    """FR-CHN-01 / FR-CMP-05: one place to see every recorded decision."""
    with owner.ctx():
        ws = owner.workspace
        services.set_consent(ws, person, "sms", "granted", "web form")
        services.set_consent(ws, person, "email", "revoked", "phone request")
    body = viewer.get("consents").json()
    assert body["meta"]["total"] == 2
    assert {r["channel"] for r in body["data"]} == {"sms", "email"}
    assert body["data"][0]["contact_email"] == person.email
    only = viewer.get("consents", channel="sms", status="granted").json()["data"]
    assert [r["source"] for r in only] == ["web form"]
    assert viewer.get("consents", q="phone request").json()["meta"]["total"] == 1
    assert viewer.get("consents", q="nobody-here").json()["meta"]["total"] == 0
    assert outsider.get("consents").json()["data"] == []
    assert outsider.client.get(viewer.url("consents")).status_code == 404
