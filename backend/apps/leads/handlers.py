"""Outbox handlers and jobs for leads. All handlers are idempotent."""
from apps.contacts.services import get_by_email
from apps.tenancy.services import get_workspace
from shared.outbox import on
from shared.scheduler import hourly

from . import importing, services


@on("contact.suppressed")
def mark_suppressed(event):
    ws = get_workspace(event.workspace_id)
    contact = get_by_email(ws, event.payload.get("email"))
    lead = services.for_contact(ws, contact.id) if contact else None
    if lead:
        services.set_status(ws, lead, "suppressed")


@hourly
def expire_import_previews(workspace):
    return importing.purge_expired(workspace)
