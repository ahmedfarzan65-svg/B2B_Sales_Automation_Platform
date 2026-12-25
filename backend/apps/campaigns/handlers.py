"""Sequence engine tick and suppression fan-out (FR-SEQ-02/03, FR-CMP-03)."""
from shared.outbox import on
from shared.scheduler import every_tick

from . import services


@every_tick
def advance_sequences(workspace):
    return services.advance_due(workspace)


@on("contact.suppressed")
def stop_suppressed(event):
    from apps.contacts.services import get_by_email
    from apps.leads.services import for_contact, set_status
    from apps.sending.services import cancel_pending
    from apps.tenancy.services import get_workspace
    ws = get_workspace(event.workspace_id)
    email, reason = event.payload["email"], event.payload.get("reason", "")
    cancel_pending(ws, email=email, reason=f"suppressed_{reason}", keep_replies=False)
    contact = get_by_email(ws, email)
    if contact is None:
        return
    services.stop_for_contact(ws, contact.id, "bounced" if reason == "bounce" else "unsubscribed")
    lead = for_contact(ws, contact.id)
    if lead is not None and lead.status != "suppressed":
        set_status(ws, lead, "suppressed")
