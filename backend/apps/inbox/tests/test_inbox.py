"""FR-INB-01..09, FR-SND-07, FR-MBX-05."""
from email.message import EmailMessage as MIME

import pytest
from django.utils import timezone

from apps.campaigns.models import CampaignEnrollment
from apps.inbox import classify, mime, services
from apps.inbox.models import EmailThread
from apps.sending import services as sending
from apps.sending.models import DeliveryEvent, SendJob
from apps.sending.tests import factory

LABELLED = [
    ("Please unsubscribe me.", "unsubscribe"), ("Take me off your list", "unsubscribe"), ("STOP", "unsubscribe"),
    ("Don't contact me again.", "unsubscribe"), ("Remove my email please", "unsubscribe"),
    ("I am out of the office until Monday.", "out_of_office"), ("Automatic reply: on annual leave", "out_of_office"),
    ("I'm currently travelling with limited access to email", "out_of_office"),
    ("Not interested, thanks.", "not_interested"), ("No thank you, we're all set.", "not_interested"),
    ("This is not a good fit for us.", "not_interested"), ("We already use another vendor.", "not_interested"),
    ("Can we schedule a call next week?", "meeting_request"), ("Are you free on Thursday?", "meeting_request"),
    ("Send me a calendar invite.", "meeting_request"), ("Let's chat, Tuesday works.", "meeting_request"),
    ("Yes please, tell me more.", "interested"), ("We are interested.", "interested"),
    ("Sounds good, send over pricing.", "interested"), ("I'd love to learn more", "interested"),
    ("How much does it cost per user?", "question"), ("Does it integrate with Salesforce?", "question"),
    ("What is the contract length?", "question"),
    ("Delivery has failed to these recipients", "bounce_or_other"), ("k", "bounce_or_other"),
]


def test_classifier_on_labelled_fixture():
    wrong = [(text, label, classify.local("", text)) for text, label in LABELLED
             if classify.local("", text)[0] != label]
    assert len(wrong) <= 1, wrong
    assert classify.local("", "ok")[1] < services.AUTO_THRESHOLD


def test_quoted_footer_is_not_an_opt_out():
    body = "Tell me more.\n\nOn Mon, 4 Jan 2027 Sam wrote:\n> Unsubscribe: http://x/unsubscribe/abc"
    assert classify.local("Re: hi", body)[0] == "interested"


@pytest.fixture
def sent(owner):
    with owner.ctx():
        ws = factory.ready_workspace(owner.workspace)
        box = factory.mailbox(ws, owner.user)
        camp = factory.blank_campaign(ws, owner.user, box)
        person = factory.contact(ws)
        job = factory.direct_job(ws, box, person, running_campaign=camp, subject="Growth at your company")
        sending.process_job(ws.id, job.id, factory.noon())
        job.refresh_from_db()
        yield ws, box, person, job


def reply_mail(job, body, **headers):
    message = MIME()
    message["From"] = job.to_email
    message["To"] = job.mailbox.email
    message["Subject"] = f"Re: {job.subject}"
    message["Message-ID"] = headers.pop("message_id", "<reply-1@client.test>")
    message["In-Reply-To"] = job.message_id
    message["References"] = job.message_id
    for key, value in headers.items():
        message[key.replace("_", "-")] = value
    message.set_content(body)
    return message.as_bytes()


@pytest.mark.django_db
def test_threading_stops_sequence_and_is_idempotent(owner, sent):
    ws, box, person, job = sent
    raw = reply_mail(job, "Yes please, tell me more.")
    thread = services.ingest(ws, box, mime.parse(raw))
    assert services.ingest(ws, box, mime.parse(raw)) is None
    assert thread.classification == "interested" and not thread.needs_review and thread.contact_id == person.id
    assert [m.direction for m in services.messages(thread)] == ["out", "in"]
    job.enrollment.refresh_from_db()
    assert job.enrollment.status == "replied"
    assert DeliveryEvent.objects.filter(send_job=job, kind="reply").count() == 1
    from apps.leads.services import for_contact
    assert for_contact(ws, person.id).status == "replied"
    from apps.crm.services import timeline
    assert timeline(ws, "contact", person.id).filter(activity_type="email.replied").exists()


@pytest.mark.django_db
def test_opt_out_suppresses_at_once(sent):
    ws, box, person, job = sent
    services.ingest(ws, box, mime.parse(reply_mail(job, "unsubscribe")))
    from apps.channels.services import consent_status
    from apps.compliance.services import suppression_reason
    assert suppression_reason(ws.id, person.email) == "suppressed_unsubscribe"
    assert consent_status(ws.id, person.id, "email") == "revoked"


@pytest.mark.django_db
def test_uncertain_reply_goes_to_review_then_actions_apply(owner, sent):
    ws, box, person, job = sent
    thread = services.ingest(ws, box, mime.parse(reply_mail(job, "hmm, maybe")))
    assert thread.needs_review and services.review_count(ws) == 1 and services.unread_count(ws) == 1
    job.enrollment.refresh_from_db()
    assert job.enrollment.status == "replied"  # even an unclear reply stops further mail
    res = owner.post(f"threads/{thread.id}/classify-review", {"label": "unsubscribe"})
    assert res.status_code == 200 and res.json()["data"]["needs_review"] is False
    from apps.compliance.services import is_suppressed
    assert is_suppressed(ws.id, person.email)


@pytest.mark.django_db
def test_out_of_office_does_not_stop_and_bounce_reports(sent):
    ws, box, person, job = sent
    services.ingest(ws, box, mime.parse(reply_mail(job, "I am out of the office.", Auto_Submitted="auto-replied")))
    job.enrollment.refresh_from_db()
    assert job.enrollment.status != "replied"
    report = MIME()
    report["From"] = "MAILER-DAEMON@mx.test"
    report["To"] = box.email
    report["Subject"] = "Undeliverable"
    report.set_content(f"Final status 5.1.1 user unknown. Original {job.message_id}")
    assert services.ingest(ws, box, mime.parse(report.as_bytes())) is None
    assert DeliveryEvent.objects.filter(send_job=job, kind="hard_bounce").exists()
    from apps.compliance.services import suppression_reason
    assert suppression_reason(ws.id, person.email) == "suppressed_bounce"


@pytest.mark.django_db
def test_unrelated_mail_is_ignored(sent):
    ws, box, *_ = sent
    message = MIME()
    message["From"], message["To"], message["Subject"] = "newsletter@random.test", box.email, "News"
    message["Message-ID"] = "<n@random.test>"
    message.set_content("hello")
    assert services.ingest(ws, box, mime.parse(message.as_bytes())) is None
    assert EmailThread.objects.count() == 0


@pytest.mark.django_db
def test_api_search_reply_assign_snooze_canned_simulate(owner, member, outsider, viewer, sent,
                                                        django_capture_on_commit_callbacks):
    ws, box, person, job = sent
    res = owner.post("dev/simulate", {"send_job_id": str(job.id), "kind": "reply", "body": "How much is it?"})
    assert res.status_code == 200, res.json()
    tid = res.json()["data"]["thread_id"]
    for params in ({"q": "how much"}, {"q": person.email}, {"q": "Growth"}, {"classification": "question"},
                   {"date_from": timezone.now().date().isoformat()}):
        assert owner.get("inbox/threads", **params).json()["meta"]["total"] == 1, params
    assert owner.get("inbox/threads", q="zzz").json()["meta"]["total"] == 0
    assert owner.get("inbox/threads", date_from="bad").status_code == 400
    detail = owner.get(f"inbox/threads/{tid}").json()["data"]
    assert len(detail["messages"]) == 2 and detail["unread"] is False
    with django_capture_on_commit_callbacks(execute=True):
        sent_reply = owner.post(f"threads/{tid}/reply", {"body": "It is 49 per user.", "idempotency_key": "k1"})
    assert sent_reply.status_code == 202, sent_reply.json()
    with django_capture_on_commit_callbacks(execute=True):
        again = owner.post(f"threads/{tid}/reply", {"body": "It is 49 per user.", "idempotency_key": "k1"})
    assert again.json()["data"]["send_job_id"] == sent_reply.json()["data"]["send_job_id"]
    with owner.ctx():
        answer = SendJob.objects.get(node_id="reply")
        assert answer.status == "sent" and answer.in_reply_to and answer.subject.startswith("Re:")
    assert len(owner.get(f"inbox/threads/{tid}").json()["data"]["messages"]) == 3
    assert owner.post(f"threads/{tid}/assign", {"user_id": str(member.user.id)}).status_code == 200
    assert owner.post(f"threads/{tid}/assign", {"user_id": str(outsider.user.id)}).status_code == 400
    assert member.get("inbox/threads", assignee="me").json()["meta"]["total"] == 1
    later = (timezone.now() + timezone.timedelta(days=1)).isoformat()
    assert owner.post(f"threads/{tid}/snooze", {"until": later}).status_code == 200
    assert owner.get("inbox/threads").json()["meta"]["total"] == 0
    assert owner.get("inbox/threads", view="snoozed").json()["meta"]["total"] == 1
    assert owner.post("inbox/canned-replies", {"name": "Pricing", "body": "49"}).status_code == 201
    assert owner.get("inbox/counts").json()["data"] == {"unread": 0, "review": 0}
    assert outsider.get(f"inbox/threads/{tid}").status_code == 404
    assert outsider.post(f"threads/{tid}/reply", {"body": "x"}).status_code == 404
    assert outsider.get("inbox/threads").json()["meta"]["total"] == 0
    assert viewer.post(f"threads/{tid}/reply", {"body": "x"}).status_code == 403


@pytest.mark.django_db
def test_sync_uses_reader_and_advances_cursor(owner, sent, monkeypatch):
    ws, box, person, job = sent
    from apps.mailboxes import transports
    box.provider, box.smtp_config = "smtp", {"imap_host": "imap.example.test"}
    box.save()
    monkeypatch.setattr("apps.mailboxes.services.secret_for", lambda mailbox: {"password": "x"})

    class Reader:
        def fetch(self, mailbox, secret, cursor):
            return [reply_mail(job, "Tell me more.")], "42"

    monkeypatch.setattr(transports, "reader_for", lambda mailbox: Reader())
    assert services.sync_mailbox(ws.id, box.id) == 1
    box.refresh_from_db()
    assert box.sync_cursor == "42" and box.last_synced_at
    assert services.sync_mailbox(ws.id, box.id) == 0
