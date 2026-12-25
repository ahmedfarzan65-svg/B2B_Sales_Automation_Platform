"""FR-CMP-01..11, FR-SND-09, NFR-PRIV-03."""
from datetime import timedelta

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from rest_framework.test import APIClient

from apps.compliance import privacy
from apps.compliance.models import SuppressionEntry
from apps.compliance.services import is_suppressed, unsubscribe_token
from apps.mailboxes.transports import SANDBOX_OUTBOX
from apps.sending import compose, services as sending
from apps.sending.models import DeliveryEvent, SendJob
from apps.sending.tests import factory

pytestmark = pytest.mark.django_db


@pytest.fixture
def sent(owner):
    with owner.ctx():
        ws = factory.ready_workspace(owner.workspace)
        box = factory.mailbox(ws, owner.user)
        camp = factory.blank_campaign(ws, owner.user, box, track_opens=True, track_clicks=True)
        person = factory.contact(ws)
        job = factory.direct_job(ws, box, person, running_campaign=camp,
                                 body="See https://example.org/a?x=1&y=2 today.")
        sending.process_job(ws.id, job.id, factory.noon())
        job.refresh_from_db()
    return ws, box, camp, person, job


def test_one_click_unsubscribe(owner, sent):
    ws, box, camp, person, job = sent
    url = f"/api/v1/public/unsubscribe/{unsubscribe_token(ws.id, person.email)}"
    anon = APIClient(enforce_csrf_checks=True)
    assert anon.get(url).json()["data"]["unsubscribed"] is False  # GET changes nothing
    page = anon.get(url, HTTP_ACCEPT="text/html")
    assert b"<form method='post'>" in page.content
    res = anon.post(url, "List-Unsubscribe=One-Click", content_type="application/x-www-form-urlencoded")
    assert res.status_code == 200, res.content
    assert anon.post(url).status_code == 200  # idempotent
    with owner.ctx():
        assert is_suppressed(ws.id, person.email)
        job.enrollment.refresh_from_db()
        assert job.enrollment.status == "unsubscribed"
        assert DeliveryEvent.objects.filter(kind="unsubscribe").count() == 1
    assert anon.post(url + "x").status_code == 404


def test_tracking_is_signed_and_disclosed(owner, sent):
    ws, box, camp, person, job = sent
    message = SANDBOX_OUTBOX[-1]["message"]
    assert "records opens and link clicks" in message.get_body(("plain",)).get_content()
    assert "/public/t/o/" in message.get_body(("html",)).get_content()
    anon = APIClient()
    token = compose.track_token(job, "https://example.org/a")
    res = anon.get(f"/api/v1/public/t/c/{token}")
    assert res.status_code == 302 and res["Location"] == "https://example.org/a"
    assert anon.get(f"/api/v1/public/t/c/{token}tampered").status_code == 404
    pixel = anon.get(f"/api/v1/public/t/o/{compose.track_token(job)}.gif")
    assert pixel.status_code == 200 and pixel["Content-Type"] == "image/gif"
    anon.get(f"/api/v1/public/t/o/{compose.track_token(job)}.gif")
    with owner.ctx():
        m = sending.metrics(ws)
        assert (m["opened"], m["clicked"], m["sent"], m["delivered"]) == (1, 1, 1, 1)


def test_suppression_api_import_export_and_protection(owner, outsider, viewer):
    res = owner.post("suppressions", {"email": "A@x.test"})
    assert res.status_code == 201 and res.json()["data"]["email"] == "a@x.test"
    upload = SimpleUploadedFile("s.csv", b"name,email\nx,b@x.test\ny,not-an-email\nz,a@x.test\nq,=cmd@x.test\n")
    imported = owner.client.post(owner.url("suppressions/import"), {"file": upload}, format="multipart")
    assert imported.json()["data"] == {"added": 2, "already_suppressed": 1, "invalid": 1}
    export = owner.get("suppressions/export").content.decode()
    assert "'=cmd@x.test" in export
    assert owner.get("suppressions", q="b@").json()["meta"]["total"] == 1
    with owner.ctx():
        opted = SuppressionEntry.objects.get(email="b@x.test")
        opted.reason = "unsubscribe"
        opted.save()
    assert owner.delete(f"suppressions/{opted.id}").status_code == 422
    assert owner.delete(f"suppressions/{res.json()['data']['id']}").status_code == 204
    assert outsider.get("suppressions").json()["meta"]["total"] == 0
    assert outsider.delete(f"suppressions/{opted.id}").status_code == 404
    assert viewer.post("suppressions", {"email": "c@x.test"}).status_code == 403


def test_dsar_export_then_delete(owner, sent):
    ws, box, camp, person, job = sent
    email = person.email
    export = owner.post("privacy/requests", {"email": email, "kind": "export"})
    assert export.status_code == 201, export.json()
    assert export.json()["data"]["result"]["emails_sent"][0]["status"] == "sent"
    assert owner.post("privacy/requests", {"email": email, "kind": "delete"}).status_code == 400
    deleted = owner.post("privacy/requests", {"email": email, "kind": "delete", "confirm": True})
    assert deleted.status_code == 201, deleted.json()
    with owner.ctx():
        job.refresh_from_db()
        assert job.contact_id is None and job.body == "" and job.to_email.endswith("@redacted.invalid")
        assert is_suppressed(ws.id, email)
        assert sending.metrics(ws)["sent"] == 1
    assert owner.get("privacy/requests").json()["meta"]["total"] == 2


def test_retention_redacts_old_content(owner, sent):
    ws, box, camp, person, job = sent
    with owner.ctx():
        assert privacy.apply_retention(ws) == 0
        SendJob.objects.filter(id=job.id).update(created_at=timezone.now() - timedelta(days=ws.retention_days + 1))
        assert privacy.apply_retention(ws) == 1
        assert privacy.apply_retention(ws) == 0


def test_contact_unsubscribe_and_domain_block_permissions(owner, sent):
    ws, box, camp, person, job = sent
    assert owner.post(f"contacts/{person.id}/unsubscribe").status_code == 200
    with owner.ctx():
        assert is_suppressed(ws.id, person.email)
    assert owner.client.get("/api/v1/platform/domain-blocks").status_code == 403


def test_suppression_event_stops_campaigns(owner):
    from shared.outbox import dispatch_pending
    from django.utils.module_loading import autodiscover_modules
    autodiscover_modules("handlers")
    with owner.ctx():
        ws = factory.ready_workspace(owner.workspace)
        box = factory.mailbox(ws, owner.user)
        camp = factory.blank_campaign(ws, owner.user, box)
        person = factory.contact(ws)
        job = factory.direct_job(ws, box, person, running_campaign=camp)
    owner.post("suppressions", {"email": person.email})
    with owner.ctx():
        dispatch_pending(ws.id)
        job.refresh_from_db()
        job.enrollment.refresh_from_db()
        assert job.status == "cancelled" and job.enrollment.status == "unsubscribed"


def _staff(actor, role):
    from apps.platform_admin.models import PlatformStaffMembership
    PlatformStaffMembership.objects.create(user=actor.user, staff_role=role)


def test_global_address_suppression_is_staff_only_and_blocks_every_workspace(owner, outsider, make_actor):
    admin, operator = make_actor("ada"), make_actor("opal")
    _staff(admin, "admin")
    _staff(operator, "operator")
    url = "/api/v1/platform/suppressions"
    body = {"email": "Never@Example.org"}
    assert owner.client.post(url, body, format="json").status_code == 403
    assert operator.client.post(url, body, format="json").status_code == 403
    res = admin.client.post(url, body, format="json")
    assert res.status_code == 201, res.json()
    entry = res.json()["data"]
    assert entry["email"] == "never@example.org" and entry["reason"] == "manual"
    assert admin.client.post(url, body, format="json").json()["data"]["id"] == entry["id"]
    listed = operator.client.get(url, {"q": "never"}).json()
    assert listed["meta"]["total"] == 1
    assert owner.client.get(url).status_code == 403
    for actor in (owner, outsider):
        with actor.ctx():
            assert is_suppressed(actor.workspace.id, "never@example.org")
        assert actor.get("suppressions").json()["meta"]["total"] == 0  # not copied into any workspace list
    assert operator.client.delete(f"{url}/{entry['id']}").status_code == 403
    assert admin.client.delete(f"{url}/{entry['id']}").status_code == 204
    with owner.ctx():
        assert not is_suppressed(owner.workspace.id, "never@example.org")


def test_global_opt_outs_cannot_be_removed(make_actor):
    from apps.compliance.services import suppress_globally
    admin = make_actor("ada")
    _staff(admin, "admin")
    entry, _ = suppress_globally("gone@example.org", "complaint", "test")
    assert admin.client.delete(f"/api/v1/platform/suppressions/{entry.id}").status_code == 422
