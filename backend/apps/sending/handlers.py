"""Worker job: deliver due email after the scheduler's transaction has committed (NFR-REL-02)."""
from django.db import transaction

from shared.scheduler import every_tick

from .services import run_due


@every_tick
def send_due(workspace):
    ws_id = workspace.id
    transaction.on_commit(lambda: run_due(ws_id))
    return 0
