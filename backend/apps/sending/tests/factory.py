"""Shared set-up for outreach tests: a workspace that is allowed to send."""
import itertools
from datetime import timedelta

from django.utils import timezone

from apps.billing.services import entitlement
from apps.contacts.services import upsert as upsert_contact
from apps.leads.services import create as create_lead
from apps.lists.services import add_leads, create as create_list
from apps.mailboxes.services import connect_sandbox
from apps.sending.services import schedule_job

ALWAYS = {"days": [0, 1, 2, 3, 4, 5, 6], "start": "00:00", "end": "23:59"}
_n = itertools.count(1)


def noon():
    """A stable instant inside any all-day window, in the past relative to nothing that matters."""
    return timezone.now().replace(hour=12, minute=0, second=0, microsecond=0)


def ready_workspace(ws, *, emails=1_000_000):
    ws.sender_identity, ws.postal_address = "Acme Outreach", "1 Canal Street, Leeds LS1 1AA"
    ws.default_send_window = ALWAYS
    ws.created_at = timezone.now() - timedelta(days=90)
    ws.save()
    ent = entitlement(ws)
    ent.limits = {**ent.limits, "emails": emails, "mailboxes": 100, "ai_tokens": 10_000_000}
    ent.save(update_fields=["limits"])
    return ws


def mailbox(ws, actor, *, limit=100000, warmup=False, email=None):
    box = connect_sandbox(ws, actor, email=email or f"sender{next(_n)}@acme.test", sender_name="Sam Sender")
    box.daily_limit, box.warmup_enabled, box.sending_window = limit, warmup, ALWAYS
    box.save()
    return box


def contact(ws, email=None, **data):
    n = next(_n)
    values = {"email": email or f"person{n}@client{n}.test", "first_name": "Pat", "last_name": f"Lee{n}",
              "job_title": "Head of Sales", **data}
    company = data.pop("company", None)
    values.pop("company", None)
    return upsert_contact(ws, values, company=company)[0]


def lead_list(ws, contacts, name=None):
    leads = [create_lead(ws, contact=c)[0] for c in contacts]
    lst = create_list(ws, name=name or f"List {next(_n)}")
    add_leads(ws, lst, [x.id for x in leads])
    return lst, leads


STEPS = [{"type": "email", "subject": "Hello {{first_name}}", "body": "Hi {{first_name}}, a quick question for you today."},
         {"type": "wait", "days": 2},
         {"type": "email", "subject": "", "body": "Hi {{first_name}}, following up on my last note to you."}]


def campaign(ws, actor, box, contacts, *, steps=None, graph=None, launch=True, **fields):
    from apps.campaigns.services import create, schedule
    lst, leads = lead_list(ws, contacts)
    data = {"name": f"Campaign {next(_n)}", "audience_list": lst, "mailbox_ids": [box.id], "send_window": ALWAYS,
            "timezone": "UTC", "steps": steps or STEPS, **fields}
    if graph:
        data["graph"] = graph
        data.pop("steps")
    row = create(ws, actor, data)
    if launch:
        schedule(ws, row, actor)
        row.refresh_from_db()
    return row, leads


def direct_job(ws, box, person, *, running_campaign, key=None, subject="Hi", body="A short note for you.", **kw):
    """A job attached to a fresh enrolment, ready to be claimed."""
    from apps.campaigns.models import CampaignEnrollment
    from apps.campaigns.services import sequence_of
    lead = create_lead(ws, contact=person)[0]
    enrollment = CampaignEnrollment.objects.create(
        workspace=ws, campaign=running_campaign, sequence=sequence_of(running_campaign), lead=lead,
        status="waiting", current_node="n1")
    return schedule_job(ws, mailbox=box, contact=person, to_email=person.email, subject=subject, body=body,
                        key=key or f"{enrollment.id}:n1", campaign=running_campaign, enrollment=enrollment,
                        node_id="n1", scheduled_at=timezone.now() - timedelta(days=1), **kw)[0]


def blank_campaign(ws, actor, box, *, status="running", **fields):
    from apps.campaigns.services import create
    row = create(ws, actor, {"name": f"Direct {next(_n)}", "mailbox_ids": [box.id], "send_window": ALWAYS,
                             "steps": STEPS, **fields})
    row.status = status
    row.save(update_fields=["status"])
    return row
