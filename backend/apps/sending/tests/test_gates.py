"""FR-SND-04, FR-CMP-01/02/04, FR-DLV-04, E.6: every reason a send is refused or postponed."""
from datetime import timedelta

import pytest
from django.utils import timezone

from apps.channels.services import set_consent
from apps.compliance.services import suppress, suppress_globally
from apps.mailboxes.transports import SANDBOX_OUTBOX
from apps.sending import services
from apps.sending.models import SendJob, SuppressionDecision

from . import factory

pytestmark = pytest.mark.django_db


@pytest.fixture
def setup(owner):
    with owner.ctx():
        ws = factory.ready_workspace(owner.workspace)
        box = factory.mailbox(ws, owner.user)
        camp = factory.blank_campaign(ws, owner.user, box)
        person = factory.contact(ws)
        job = factory.direct_job(ws, box, person, running_campaign=camp)
        yield ws, box, camp, person, job


def run(ws, job, now=None):
    services.process_job(ws.id, job.id, now or factory.noon())
    job.refresh_from_db()
    return job


def test_allowed_send_records_everything(setup):
    ws, box, camp, person, job = setup
    SANDBOX_OUTBOX.clear()
    assert run(ws, job).status == "sent"
    assert SuppressionDecision.objects.get(send_job=job).allowed
    message = SANDBOX_OUTBOX[-1]["message"]
    assert message["List-Unsubscribe"].startswith("<http")
    assert message["List-Unsubscribe-Post"] == "List-Unsubscribe=One-Click"
    text = message.get_body(("plain",)).get_content()
    assert "Unsubscribe: http" in text and ws.postal_address in text and "Acme Outreach" in text
    from apps.billing.services import used
    assert used(ws, "emails") == 1
    from apps.audit.services import query
    assert query(ws, "email.sent").count() == 1


def test_second_processing_never_resends(setup):
    ws, _, _, _, job = setup
    run(ws, job)
    before = len(SANDBOX_OUTBOX)
    assert services.process_job(ws.id, job.id, factory.noon()) is None
    assert len(SANDBOX_OUTBOX) == before


def _kill(ws, box, camp, person, job):
    from apps.platform_admin.services import set_kill_switch
    set_kill_switch(True, "incident", None)


def _suspend(ws, *_):
    ws.status = "suspended"
    ws.save()


def _paused_campaign(ws, box, camp, *_):
    camp.status = "paused"
    camp.save()


def _no_identity(ws, *_):
    ws.sender_identity = ""
    ws.save()


def _no_address(ws, *_):
    ws.postal_address = ""
    ws.save()


def _paused_mailbox(ws, box, *_):
    box.status = "paused"
    box.save()


def _unhealthy(ws, box, *_):
    box.health_score = 10
    box.save()


def _window(ws, box, *_):
    box.sending_window = {"days": [0, 1, 2, 3, 4, 5, 6], "start": "02:00", "end": "03:00"}
    box.save()


def _mailbox_cap(ws, box, *_):
    box.daily_limit = 0
    box.save()


def _plan_cap(ws, *_):
    factory.ready_workspace(ws, emails=0)


def _new_account(ws, box, camp, person, job):
    ws.created_at = timezone.now()
    ws.save()
    others = [factory.contact(ws) for _ in range(3)]
    for other in others:
        j = factory.direct_job(ws, box, other, running_campaign=camp)
        SendJob.objects.filter(id=j.id).update(status="sent", locked_at=factory.noon())


@pytest.mark.parametrize("arrange,reason", [
    (_kill, "kill_switch"), (_suspend, "workspace_inactive"), (_paused_campaign, "campaign_not_running"),
    (_no_identity, "missing_sender_identity"), (_no_address, "missing_postal_address"),
    (_paused_mailbox, "mailbox_inactive"), (_unhealthy, "mailbox_unhealthy"), (_window, "outside_window"),
    (_mailbox_cap, "mailbox_daily_cap"), (_plan_cap, "plan_cap"), (_new_account, "new_account_cap"),
])
def test_temporary_reasons_postpone(setup, arrange, reason, monkeypatch):
    ws, box, camp, person, job = setup
    monkeypatch.setattr(services, "NEW_ACCOUNT_DAILY_CAP", 3)
    arrange(ws, box, camp, person, job)
    before = len(SANDBOX_OUTBOX)
    now = factory.noon()
    run(ws, job, now)
    assert (job.status, job.block_reason) == ("pending", reason)
    assert job.scheduled_at > now and len(SANDBOX_OUTBOX) == before


def _suppressed(ws, box, camp, person, job):
    suppress(ws, person.email, "manual")


def _global(ws, box, camp, person, job):
    suppress_globally(person.email, "complaint", "platform")


def _domain(ws, box, camp, person, job):
    from apps.compliance.models import GlobalDomainBlock
    GlobalDomainBlock.objects.create(domain=person.email.split("@")[1])


def _revoked(ws, box, camp, person, job):
    set_consent(ws, person, "email", "revoked", "asked")


def _invalid(ws, box, camp, person, job):
    person.email_status = "invalid"
    person.save()


def _gdpr(ws, box, camp, person, job):
    from apps.companies.services import upsert
    person.company = upsert(ws, {"name": "Berlin GmbH", "domain": "berlin.test", "geography": "Germany"})[0]
    person.save()


def _purchased(ws, box, camp, person, job):
    lst, _ = factory.lead_list(ws, [])
    lst.flagged_purchased = True
    lst.save()
    camp.audience_list = lst
    camp.save()


def _changed(ws, box, camp, person, job):
    person.email = "new-address@client.test"
    person.save()


def _merge(ws, box, camp, person, job):
    SendJob.objects.filter(id=job.id).update(body="Hi {{first_name}}")


def _cooldown(ws, box, camp, person, job):
    other = factory.blank_campaign(ws, None, box)
    SendJob.objects.create(workspace=ws, campaign=other, mailbox=box, contact=person, to_email=person.email,
                           subject="x", body="y", idempotency_key="old", message_id="<old@x.test>",
                           scheduled_at=timezone.now(), status="sent", locked_at=timezone.now() - timedelta(days=2))


@pytest.mark.parametrize("arrange,reason", [
    (_suppressed, "suppressed_manual"), (_global, "suppressed_complaint"), (_domain, "domain_blocked"),
    (_revoked, "consent_revoked"), (_invalid, "email_invalid"), (_gdpr, "missing_lawful_basis"),
    (_purchased, "purchased_list"), (_changed, "recipient_changed"), (_merge, "unfilled_merge_field"),
    (_cooldown, "cooldown"),
])
def test_permanent_reasons_block(setup, arrange, reason):
    ws, box, camp, person, job = setup
    arrange(ws, box, camp, person, job)
    before = len(SANDBOX_OUTBOX)
    run(ws, job)
    assert (job.status, job.block_reason) == ("blocked", reason)
    assert len(SANDBOX_OUTBOX) == before
    assert SuppressionDecision.objects.get(send_job=job).reason == reason
    job.enrollment.refresh_from_db()
    assert job.enrollment.status == "blocked" and job.enrollment.block_reason == reason


@pytest.mark.parametrize("field,value,reason", [
    ("status", "archived", "campaign_closed"), ("enrollment", "stopped", "enrollment_stopped")])
def test_closed_work_is_cancelled(setup, field, value, reason):
    ws, _, camp, _, job = setup
    target = camp if field == "status" else job.enrollment
    target.status = value
    target.save()
    assert (run(ws, job).status, job.block_reason) == ("cancelled", reason)


def test_warmup_ramp(setup):
    ws, box, *_ = setup
    from apps.mailboxes.services import effective_cap
    box.daily_limit, box.warmup_enabled, box.warmup_start, box.warmup_step = 40, True, 10, 5
    box.warmup_started_at = timezone.now()
    assert effective_cap(box) == 10
    assert effective_cap(box, timezone.now() + timedelta(days=3, hours=1)) == 25
    assert effective_cap(box, timezone.now() + timedelta(days=60)) == 40
    box.throttle_factor = 0.5
    assert effective_cap(box) == 5
