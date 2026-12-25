"""Background execution of enrichment runs and column runs. Idempotent."""
from apps.tenancy.services import get_workspace
from shared.errors import NotFound
from shared.outbox import on
from shared.scheduler import hourly

from . import columns, services


@on("enrichment.run")
def run_chunk(event):
    ws = get_workspace(event.workspace_id)
    services.execute_chunk(ws, event.payload["run_id"], event.payload.get("cache_ttl_days", 30))


@on("enrichment.column")
def run_column(event):
    ws = get_workspace(event.workspace_id)
    try:
        column = columns.require(ws, event.payload["column_id"])
    except NotFound:
        return  # deleted while queued
    columns.apply(ws, column, event.payload["lead_ids"])


@hourly
def purge_expired(workspace):
    return services.purge_expired(workspace)
