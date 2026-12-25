"""Outbox events become webhook deliveries (FR-INT-04, FR-INT-05)."""
from shared.outbox import on
from shared.scheduler import every_tick

from . import services


def _enrich_lead(event):
    """Zapier/n8n users need more than an id. Contact fields only; nothing secret."""
    from apps.leads import services as leads
    from apps.tenancy.services import get_workspace
    lead = leads.get(get_workspace(event.workspace_id), event.payload.get("lead_id"))
    if lead is None or lead.contact is None:
        return event.payload
    from apps.contacts import services as contacts
    fields = contacts.merge_fields(lead.contact)
    return {**event.payload, **{k: fields.get(k) for k in
                                ("email", "first_name", "last_name", "job_title", "company_name")}}


@on("lead.created")
def lead_created(event):
    services.queue_event(event.workspace_id, "lead.created", event.id, _enrich_lead(event))


@on("email.replied")
def email_replied(event):
    services.queue_event(event.workspace_id, "email.replied", event.id, event.payload)


@on("deal.stage_changed")
def deal_stage_changed(event):
    services.queue_event(event.workspace_id, "deal.stage_changed", event.id, event.payload)


@every_tick
def deliver_webhooks(workspace):
    return services.deliver_due(workspace)
