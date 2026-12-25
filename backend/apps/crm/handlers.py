"""Keep the CRM in step with lead events (FR-CRM-05). Idempotent: the outbox marks each event once."""
from shared.outbox import on

from . import automations, services


REPLY_POINTS = {"meeting_request": 40, "interested": 30}
NO_ENGAGEMENT = ("out_of_office", "unsubscribe", "bounce_or_other", "not_interested")


@on("email.replied")
def reply_raises_engagement(event):
    """FR-CRM-08: a reply is the strongest engagement signal (opens and clicks are counted by sending)."""
    from apps.leads import services as leads
    from apps.tenancy.services import get_workspace
    contact_id, label = event.payload.get("contact_id"), event.payload.get("label")
    if contact_id and label not in NO_ENGAGEMENT:
        leads.add_engagement(get_workspace(event.workspace_id), contact_id, REPLY_POINTS.get(label, 15))


@on("lead.status_changed")
def lead_status_changed(event):
    from apps.leads import services as leads
    from apps.tenancy.services import get_workspace
    lead = leads.get(get_workspace(event.workspace_id), event.payload.get("lead_id"))
    if lead is not None and lead.contact_id:
        services.log_activity(event.workspace_id, "contact", lead.contact_id, "lead_status",
                              f"Lead status changed from {event.payload.get('from')} to {event.payload.get('to')}",
                              event.payload)


def _automate(event, trigger):
    from apps.tenancy.services import get_workspace
    automations.run(get_workspace(event.workspace_id), trigger, event.payload)


@on("email.replied")
def rules_on_reply(event):
    _automate(event, "reply_received")


@on("deal.stage_changed")
def rules_on_stage(event):
    _automate(event, "deal_stage_changed")


@on("lead.created")
def rules_on_lead(event):
    _automate(event, "lead_created")
