"""Cache invalidation and the scheduled weekly summary (FR-ANA-06)."""
from shared.cache import invalidate
from shared.outbox import on
from shared.scheduler import hourly

from . import services


def _invalidate(event):
    invalidate(event.workspace_id, "analytics")


for _event in ("lead.created", "lead.status_changed", "email.replied", "email.bounced", "deal.stage_changed",
               "contact.suppressed", "campaign.scheduled"):
    on(_event)(_invalidate)


@hourly
def weekly_summary(workspace):
    return services.send_weekly_summary(workspace)
