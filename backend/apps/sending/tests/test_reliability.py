"""NFR-REL-01/02, NFR-PERF-03, FR-SND-02/03/05."""
import os
import random
import time
from collections import Counter
from datetime import datetime, timedelta, timezone as tz

import pytest
from django.utils import timezone

from apps.mailboxes import transports
from apps.sending import services
from apps.sending.models import SendAttempt, SendJob
from apps.sending.schedule import plan_slots

from . import factory


class WorkerCrash(BaseException):
    """Kills the worker: not an Exception, so nothing may swallow it."""


class Chaos:
    def __init__(self, seed=7, rates=(0.01, 0.01, 0.02, 0.01)):
        self.rng, self.rates, self.delivered = random.Random(seed), rates, Counter()

    def send(self, mailbox, secret, message, recipient):
        roll, edge = self.rng.random(), 0
        for kind, rate in zip(("crash_before", "crash_after", "refused", "lost_reply"), self.rates):
            edge += rate
            if roll < edge:
                if kind == "crash_before":
                    raise WorkerCrash
                if kind == "refused":
                    raise transports.NotSent("smtp_451", retryable=True)
                self.delivered[message["Message-ID"]] += 1
                if kind == "crash_after":
                    raise WorkerCrash
                raise TimeoutError("no answer after DATA")
        self.delivered[message["Message-ID"]] += 1
        return "ok"


def drain(ws_id, expected_pending):
    """Run workers, restarting after every crash and letting time pass, until the queue is empty."""
    now = factory.noon()
    for rounds in range(2000):
        try:
            services.run_due(ws_id, now=now, limit=2000)
        except WorkerCrash:
            continue
        if not expected_pending():
            return now
        now += timedelta(minutes=20)
    raise AssertionError("queue did not drain")


@pytest.mark.django_db
def test_ten_thousand_sends_with_faults_produce_no_duplicates(owner, monkeypatch):
    total = int(os.environ.get("FAULT_SENDS", 10_000))
    chaos = Chaos()
    monkeypatch.setattr(transports, "transport_for", lambda mailbox, recipient: chaos)
    with owner.ctx():
        ws = factory.ready_workspace(owner.workspace)
        box = factory.mailbox(ws, owner.user)
        camp = factory.blank_campaign(ws, owner.user, box, cooldown_days=0)
        person = factory.contact(ws)

        def make(i):
            return services.schedule_job(
                ws, mailbox=box, contact=person, to_email=person.email, subject="Hi", body="A note.",
                key=f"fault-{i}", node_id=services.REPLY_NODE, scheduled_at=factory.noon() - timedelta(hours=1))

        for i in range(total):
            make(i)
        for i in range(0, total, 10):  # a retried producer must get the same job back
            assert make(i)[1] is False
        jobs = SendJob.objects.filter(workspace=ws)
        assert jobs.count() == total
        end = drain(ws.id, lambda: jobs.filter(status__in=("pending", "sending")).exists())
        services.run_due(ws.id, now=end + timedelta(days=1))

        assert max(chaos.delivered.values()) == 1, "duplicate delivery"
        states = dict(Counter(jobs.values_list("status", flat=True)))
        assert set(states) <= {"sent", "uncertain", "failed"}, states
        by_state = dict(jobs.values_list("message_id", "status"))
        assert all(by_state[m] in ("sent", "uncertain") for m in chaos.delivered)
        assert all(m in chaos.delivered for m, s in by_state.items() if s == "sent")
        assert states["uncertain"] > 0 and states["sent"] > total * 0.9
        assert SendAttempt.objects.filter(workspace=ws, result="sent").count() == states["sent"]


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_claim_is_committed_before_the_network_call_and_survives_a_crash(make_actor, monkeypatch):
    """NFR-REL-02: a second connection sees `sending` while the transport runs."""
    from django.db import connection
    import psycopg

    actor = make_actor("crash")
    with actor.ctx():
        ws = factory.ready_workspace(actor.workspace)
        box = factory.mailbox(ws, actor.user)
        camp = factory.blank_campaign(ws, actor.user, box)
        job = factory.direct_job(ws, box, factory.contact(ws), running_campaign=camp)
    seen = []

    class Dies:
        def send(self, *args):
            params = connection.settings_dict
            with psycopg.connect(dbname=params["NAME"], user=params["USER"], password=params["PASSWORD"],
                                 host=params["HOST"], port=params["PORT"]) as other:
                other.execute("SELECT set_config('app.workspace_id', %s, true)", [str(ws.id)])
                seen.append(other.execute("SELECT status FROM send_job WHERE id = %s", [job.id]).fetchone()[0])
            raise WorkerCrash

    monkeypatch.setattr(transports, "transport_for", lambda mailbox, recipient: Dies())
    assert connection.get_autocommit()
    with pytest.raises(WorkerCrash):
        services.run_due(ws.id, now=factory.noon())
    assert seen == ["sending"]
    services.run_due(ws.id, now=factory.noon() + timedelta(minutes=30))
    with actor.ctx():
        job.refresh_from_db()
        assert job.status == "uncertain" and job.attempts == 1
    assert seen == ["sending"], "an uncertain send must never be retried"


@pytest.mark.django_db
def test_refusals_retry_with_backoff_then_fail_and_bounces_suppress(owner, monkeypatch):
    outcomes = [transports.NotSent("smtp_451", retryable=True)] * 5

    class Refuses:
        def send(self, *args):
            raise outcomes.pop(0) if outcomes else transports.NotSent("smtp_recipient_550", bounce=True)

    monkeypatch.setattr(transports, "transport_for", lambda mailbox, recipient: Refuses())
    with owner.ctx():
        ws = factory.ready_workspace(owner.workspace)
        box = factory.mailbox(ws, owner.user)
        camp = factory.blank_campaign(ws, owner.user, box)
        first = factory.direct_job(ws, box, factory.contact(ws), running_campaign=camp)
        now = factory.noon()
        for attempt in range(1, 6):
            # Retries are scheduled from the real clock, so step past whatever time was stored.
            first.refresh_from_db()
            services.process_job(ws.id, first.id, max(now, first.scheduled_at) + timedelta(seconds=1))
        first.refresh_from_db()
        assert first.status == "failed" and first.attempts == 5
        from apps.billing.services import used
        assert used(ws, "emails") == 0  # reservations released
        second = factory.direct_job(ws, box, factory.contact(ws), running_campaign=camp)
        services.process_job(ws.id, second.id, now)
        from apps.compliance.services import suppression_reason
        assert suppression_reason(ws.id, second.to_email) == "suppressed_bounce"


def test_scheduling_100k_a_day_has_no_drift():
    start = datetime(2027, 1, 4, 0, 0, tzinfo=tz.utc)  # a Monday
    window = {"days": [0, 1, 2, 3, 4], "start": "09:00", "end": "17:00"}
    began = time.perf_counter()
    slots = list(plan_slots(start, 100_000, daily_cap=100_000, window=window, rng=random.Random(1)))
    assert time.perf_counter() - began < 10
    assert len(slots) == 100_000
    opening, closing = start.replace(hour=9), start.replace(hour=17)
    assert opening <= slots[0] and slots[-1] < closing
    step = 8 * 3600 / 100_000
    worst = max((s - opening).total_seconds() - i * step for i, s in enumerate(slots))
    assert 0 <= worst < step  # the last slot is as punctual as the first


def test_slots_respect_cap_window_weekends_and_partial_first_day():
    window = {"days": [0, 1, 2, 3, 4], "start": "09:00", "end": "17:00"}
    start = datetime(2027, 1, 8, 13, 0, tzinfo=tz.utc)  # Friday, half the day left
    slots = list(plan_slots(start, 25, daily_cap=10, window=window, tz_name="UTC", rng=random.Random(2)))
    per_day = Counter(s.date().isoformat() for s in slots)
    assert per_day == {"2027-01-08": 5, "2027-01-11": 10, "2027-01-12": 10}
    assert all(9 <= s.hour < 17 and s.weekday() < 5 and s >= start for s in slots)
    assert slots == sorted(slots)


@pytest.mark.django_db
def test_live_email_is_opt_in_and_allow_listed(settings):
    assert transports.is_live("a@b.test") is False
    settings.EMAIL_LIVE_SENDING, settings.EMAIL_ALLOWLIST = True, []
    assert transports.is_live("a@b.test") is False  # NFR-PRIV-03: no allow-list, no live mail
    settings.EMAIL_ALLOWLIST = ["pilot@team.test"]
    assert transports.is_live("Pilot@team.test") and not transports.is_live("stranger@x.test")


@pytest.mark.django_db
def test_worker_tick_advances_and_sends(owner, django_capture_on_commit_callbacks):
    from shared.scheduler import run_tick
    with owner.ctx():
        ws = factory.ready_workspace(owner.workspace)
        box = factory.mailbox(ws, owner.user)
        factory.campaign(ws, owner.user, box, [factory.contact(ws)])
        from apps.campaigns.models import CampaignEnrollment
        CampaignEnrollment.objects.filter(workspace=ws).update(next_step_at=timezone.now())
    with django_capture_on_commit_callbacks(execute=True):
        run_tick()
    with owner.ctx():
        SendJob.objects.filter(workspace=ws).update(scheduled_at=timezone.now())
    with django_capture_on_commit_callbacks(execute=True):
        run_tick()
    with owner.ctx():
        assert SendJob.objects.get(workspace=ws).status == "sent"


def test_terminal_send_failure_alerts_the_console_once(owner):
    """NFR-OBS-02: inject a permanent provider error and check the alert arrives, without repeats."""
    from apps.mailboxes.transports import NotSent
    from apps.platform_admin.models import JobAlert
    from apps.sending.services import _finish_failed
    from shared.db import platform_context

    with owner.ctx():
        ws = factory.ready_workspace(owner.workspace)
        box = factory.mailbox(ws, owner.user)
        campaign = factory.blank_campaign(ws, owner.user, box)
        for n in range(2):
            job = factory.direct_job(ws, box, factory.contact(ws, email=f"a{n}@target.test"), running_campaign=campaign)
            _finish_failed(ws, job, NotSent("auth_failed", retryable=False))
    with platform_context():
        assert JobAlert.objects.filter(source="sending", message__contains="auth_failed").count() == 1


@pytest.mark.django_db
def test_campaign_verifies_an_unchecked_address_before_queueing(owner, django_capture_on_commit_callbacks):
    """FR-ENR-04: the status is stored before the first email is queued."""
    from shared.scheduler import run_tick
    with owner.ctx():
        ws = factory.ready_workspace(owner.workspace)
        box = factory.mailbox(ws, owner.user)
        person = factory.contact(ws)
        factory.campaign(ws, owner.user, box, [person])
        type(person).objects.filter(pk=person.pk).update(email_status="unknown", attributes={})
        from apps.campaigns.models import CampaignEnrollment
        CampaignEnrollment.objects.filter(workspace=ws).update(next_step_at=timezone.now())
    with django_capture_on_commit_callbacks(execute=True):
        run_tick()
    with owner.ctx():
        person.refresh_from_db()
        assert person.email_status == "valid"
        assert SendJob.objects.filter(workspace=ws).count() == 1
