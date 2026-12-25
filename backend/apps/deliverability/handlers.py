"""Hourly health snapshot and campaign auto-pause (FR-DLV-01/02, FR-SND-10)."""
from django.conf import settings

from shared.scheduler import hourly

from . import services


@hourly
def snapshot_health(workspace):
    from apps.campaigns.services import running_ids
    from apps.mailboxes.services import active_mailboxes
    boxes = active_mailboxes(workspace)
    for mailbox in boxes:
        services.evaluate(workspace, mailbox)
        services.snapshot(workspace, mailbox)
    for campaign_id in running_ids(workspace):
        services.evaluate_campaign(workspace, campaign_id)
    return len(boxes)


@hourly
def monitor_blocklists(workspace):
    return services.monitor_blocklists(workspace) if settings.DNSBL_MONITORING else 0
