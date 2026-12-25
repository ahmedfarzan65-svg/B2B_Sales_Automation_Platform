"""ICP generation worker and website change detection (FR-ICP-02, FR-ICP-08)."""
import logging

from apps.tenancy.services import get_workspace, notify
from shared.errors import APIError
from shared.outbox import on
from shared.scheduler import hourly

from . import services

log = logging.getLogger("worker")


@on("icp.generate")
def generate(event):
    services.run_job(get_workspace(event.workspace_id), event.payload["job_id"])


@hourly
def check_websites(workspace):
    changed = 0
    for icp in services.stale_active_icps(workspace):
        try:
            if services.refresh(workspace, icp, None).get("changed"):
                notify(workspace.id, "icp.website_changed", f"Website changed for {icp.name}",
                       "A new draft was generated for review.", f"/app/w/{workspace.id}/icps/{icp.id}")
                changed += 1
        except APIError as exc:
            log.info("website check skipped for icp %s: %s", icp.id, exc.detail)
    return changed
