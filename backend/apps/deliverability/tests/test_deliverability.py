"""FR-DLV-01..07, FR-SND-10, FR-MBX-08."""
from decimal import Decimal

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.deliverability import services
from apps.deliverability.models import DeliverabilityPolicy
from apps.sending import services as sending
from apps.sending.models import SendJob
from apps.sending.tests import factory

pytestmark = pytest.mark.django_db


def history(ws, box, camp, n):
    person = factory.contact(ws)
    jobs = []
    for i in range(n):
        jobs.append(SendJob.objects.create(
            workspace=ws, mailbox=box, campaign=camp, to_email=f"r{i}@x{i}.test", subject="s", body="b",
            idempotency_key=f"h-{box.id}-{i}", message_id=f"<{box.id}-{i}@x.test>", scheduled_at=timezone.now(),
            status="sent", sent_at=timezone.now(), locked_at=timezone.now(), contact=person if i == 0 else None))
    return jobs


@pytest.fixture
def setup(owner):
    with owner.ctx():
        ws = factory.ready_workspace(owner.workspace)
        box = factory.mailbox(ws, owner.user)
        camp = factory.blank_campaign(ws, owner.user, box)
        yield ws, box, camp


def test_bounces_throttle_then_pause(setup):
    ws, box, camp = setup
    jobs = history(ws, box, camp, 40)
    sending.record_event(ws, jobs[1], "hard_bounce")
    box.refresh_from_db()
    assert box.status == "active"
    sending.record_event(ws, jobs[2], "soft_bounce")
    sending.record_event(ws, jobs[3], "hard_bounce")
    assert sending.record_event(ws, jobs[3], "hard_bounce") is False
    box.refresh_from_db()
    assert box.status == "paused" and "Bounce rate" in box.pause_reason and box.throttle_factor == Decimal("0.50")
    services.evaluate_campaign(ws, camp.id)
    camp.refresh_from_db()
    assert camp.status == "paused"


def test_two_complaints_pause_even_on_a_small_sample(setup):
    ws, box, camp = setup
    jobs = history(ws, box, camp, 5)
    sending.record_event(ws, jobs[1], "complaint")
    sending.record_event(ws, jobs[2], "complaint")
    box.refresh_from_db()
    assert box.status == "paused" and "Complaint" in box.pause_reason


def test_resume_measures_from_now(owner, setup):
    ws, box, camp = setup
    jobs = history(ws, box, camp, 25)
    for job in jobs[1:4]:
        sending.record_event(ws, job, "hard_bounce")
    assert owner.post(f"mailboxes/{box.id}/resume").status_code == 200
    box.refresh_from_db()
    SendJob.objects.filter(workspace=ws).update(sent_at=timezone.now() - timezone.timedelta(minutes=5))
    services.evaluate(ws, box)
    box.refresh_from_db()
    assert box.status == "active" and box.health_score == 100


def test_complaint_threshold_stays_below_bulk_limit(owner, setup):
    ws, *_ = setup
    assert owner.patch("deliverability/policy", {"max_complaint_rate": "0.00300"}).status_code == 400
    assert owner.patch("deliverability/policy", {"max_complaint_rate": "0.00200"}).status_code == 200
    with pytest.raises(IntegrityError), transaction.atomic():
        DeliverabilityPolicy.objects.filter(workspace=ws).update(max_complaint_rate=Decimal("0.004"))


def test_health_endpoints_throttle_and_placement(owner, outsider, viewer, setup):
    from shared.scheduler import run_housekeeping
    ws, box, camp = setup
    history(ws, box, camp, 3)
    run_housekeeping()
    res = owner.get(f"mailboxes/{box.id}/health")
    assert res.status_code == 200, res.content
    health = res.json()["data"]
    assert health["sent"] == 3 and health["history"] and health["advice"]
    overview = owner.get("deliverability").json()["data"]
    assert overview["mailboxes"][0]["todays_cap"] == box.daily_limit and len(overview["series"]) == 30
    assert owner.post(f"campaigns/{camp.id}/throttle-or-pause", {"action": "throttle"}).status_code == 200
    box.refresh_from_db()
    assert box.throttle_factor == Decimal("0.50")
    paused = owner.post(f"campaigns/{camp.id}/throttle-or-pause", {"action": "pause"})
    assert paused.json()["data"]["status"] == "paused"
    seeds = owner.post("deliverability/placement-test", {"mailbox_id": str(box.id), "seeds": [owner.user.email],
                                                         "subject": "Seed", "body": "Body"})
    assert seeds.status_code == 200, seeds.json()
    assert seeds.json()["data"]["results"][0]["status"] == "sent", seeds.json()
    outside = owner.post("deliverability/placement-test", {"mailbox_id": str(box.id), "seeds": ["a@b.test"],
                                                           "subject": "S", "body": "B"})
    assert outside.status_code == 422
    assert outsider.get(f"mailboxes/{box.id}/health").status_code == 404
    assert viewer.patch("deliverability/policy", {"min_sample": 5}).status_code == 403


# ---- blocklist monitoring and ramp projection (no network: the resolver is injected) ------------------------

def _resolver(listed=(), ips=(), broken=()):
    from apps.deliverability import blocklist
    zones = {**blocklist.DOMAIN_ZONES, **blocklist.IP_ZONES}
    entries = {f"{canary}.{zone}": ["127.0.0.2"] for zone, canary in zones.items()}
    entries.update({name: ["127.0.0.2"] for name in listed})

    def resolve(name):
        if any(name.endswith(zone) for zone in broken):
            raise blocklist.LookupFailed("Timeout")
        return list(ips) if name == "send.example" else entries.get(name, [])

    return resolve


def test_blocklist_statuses_never_call_an_unanswered_list_clean():
    from apps.deliverability import blocklist
    assert blocklist.check("send.example", _resolver())["status"] == "clear"
    result = blocklist.check("send.example", _resolver(
        listed=["4.3.2.8.bl.spamcop.net"], ips=["8.2.3.4", "10.0.0.1"]))
    assert result["status"] == "listed"
    assert {r["target"] for r in result["results"]} == {"send.example", "8.2.3.4"}  # private address skipped
    assert blocklist.check("send.example", _resolver(broken=["multi.surbl.org"]))["status"] == "unknown"
    # A resolver that answers nothing at all (refused by the list) is unknown, not clean.
    assert blocklist.check("send.example", lambda name: [])["status"] == "unknown"
    assert blocklist.check("send.example", lambda name: ["127.255.255.254"])["status"] == "unknown"


def test_blocklist_check_notifies_once_and_monitoring_is_daily(owner, viewer, monkeypatch, settings):
    from datetime import timedelta

    from django.utils import timezone

    from apps.deliverability import blocklist, handlers, services
    from apps.mailboxes.services import add_domain
    with owner.ctx():
        row = add_domain(owner.workspace, owner.user, "send.example")
    monkeypatch.setattr(blocklist, "system_resolver", _resolver(listed=["send.example.dbl.spamhaus.org"]))
    path = f"domains/{row.id}/blocklist-check"
    assert viewer.post(path).status_code == 403
    res = owner.post(path)
    assert res.status_code == 200 and res.json()["data"]["blocklist"]["status"] == "listed"
    owner.post(path)
    notes = owner.get("notifications").json()["data"]["items"]
    assert [n["title"] for n in notes] == ["send.example is on a blocklist"]
    assert owner.get("deliverability").json()["data"]["domains"][0]["blocklist"]["status"] == "listed"

    monkeypatch.setattr(blocklist, "system_resolver", _resolver(broken=["dbl.spamhaus.org"]))
    assert owner.post(path).json()["data"]["blocklist"]["status"] == "listed"  # a timeout does not clear it
    with owner.ctx():
        assert handlers.monitor_blocklists(owner.workspace) == 0  # off under test
        settings.DNSBL_MONITORING = True
        assert handlers.monitor_blocklists(owner.workspace) == 0  # checked moments ago
        assert services.monitor_blocklists(owner.workspace, now=timezone.now() + timedelta(days=2)) == 1


def test_ramp_projection(owner, viewer, outsider):
    from apps.mailboxes.services import connect_sandbox
    with owner.ctx():
        box = connect_sandbox(owner.workspace, owner.user, email="ramp@send.example")
    path = f"mailboxes/{box.id}/ramp"
    data = viewer.get(path, days=10, daily_limit=30, warmup_start=10, warmup_step=5).json()["data"]
    assert [d["cap"] for d in data["days"]][:6] == [10, 15, 20, 25, 30, 30]
    assert data["full_volume_on_day"] == 5 and data["total"] == 10 + 15 + 20 + 25 + 30 * 6
    flat = owner.get(path, warmup_step=0).json()["data"]
    assert flat["full_volume_on_day"] is None
    assert owner.get(path, days=1000).status_code == 400
    assert outsider.client.get(outsider.url(path, owner.workspace)).status_code == 404
