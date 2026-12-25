"""Inbound sync for connected mailboxes (FR-MBX-05, FR-INB-01)."""
from django.db import transaction
from django.utils import timezone

from shared.scheduler import every_tick

from .services import sync_mailbox

SYNC_SECONDS = 60


@every_tick
def sync_inboxes(workspace):
    from apps.mailboxes.services import syncable
    now = timezone.now()
    for box in syncable(workspace):
        if box.last_synced_at is None or (now - box.last_synced_at).total_seconds() >= SYNC_SECONDS:
            ws_id, box_id = workspace.id, box.id
            transaction.on_commit(lambda w=ws_id, b=box_id: sync_mailbox(w, b))
    return 0
