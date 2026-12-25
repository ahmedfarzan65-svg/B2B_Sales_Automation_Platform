"""Platform console operations (FR-ADM-01..06, FR-CMP-08, NFR-OBS-02).

Workspace tables are protected by row level security, so anything workspace-scoped is read inside
`workspace_context`, one workspace at a time.
"""
from django.db import transaction
from django.db.models import Count, Min, Q
from django.utils import timezone

from shared.db import workspace_context
from shared.errors import Conflict, Invalid, NotFound, RuleFailed
from shared.models import OutboxEvent

from . import directory, services
from .models import JobAlert


def _audit(workspace_id, actor, action, metadata=None):
    from apps.audit.services import record
    record(workspace_id, actor, action, metadata=metadata, actor_type="staff")


def _queues(workspace_id):
    """Counts for one workspace. Call inside workspace_context."""
    from apps.integrations import services as integrations
    from apps.strategist import services as strategist
    events = OutboxEvent.objects.filter(workspace_id=workspace_id).aggregate(
        pending=Count("id", filter=Q(published_at=None, failed_at=None)),
        failed=Count("id", filter=Q(failed_at__isnull=False)),
        oldest=Min("created_at", filter=Q(published_at=None, failed_at=None)))
    return {"outbox": events, "webhooks": integrations.delivery_counts(workspace_id),
            "strategist": strategist.run_counts(workspace_id)}


def workspace_row(workspace):
    from apps.billing.services import usage_summary
    members = directory.memberships().filter(workspace_id=workspace.id).count()
    with workspace_context(workspace.id):
        usage = usage_summary(workspace)
    return {"id": str(workspace.id), "name": workspace.name, "status": workspace.status,
            "workspace_type": workspace.workspace_type, "created_at": workspace.created_at,
            "members": members, "plan": usage["plan"], "usage": usage["meters"]}


def get_workspace(workspace_id):
    workspace = directory.workspaces().filter(id=workspace_id).first()
    if workspace is None:
        raise NotFound()
    return workspace


@transaction.atomic
def set_suspended(workspace_id, suspended, reason, actor):
    """FR-ADM-05: read-only for members, background jobs stop, no data is removed."""
    workspace = get_workspace(workspace_id)
    wanted = "suspended" if suspended else "active"
    if workspace.status == wanted:
        raise Conflict(f"The workspace is already {wanted}.")
    workspace.status = wanted
    workspace.save(update_fields=["status"])
    with workspace_context(workspace.id):
        _audit(workspace.id, actor, "platform.workspace.suspended" if suspended else
               "platform.workspace.reactivated", {"reason": reason})
    return workspace


def health():
    """FR-ADM-03."""
    totals = {"outbox_pending": 0, "outbox_failed": 0, "webhooks_pending": 0, "webhooks_failed": 0,
              "strategist_queued": 0, "strategist_failed": 0}
    oldest = None
    for workspace in directory.workspaces():
        with workspace_context(workspace.id):
            q = _queues(workspace.id)
        totals["outbox_pending"] += q["outbox"]["pending"]
        totals["outbox_failed"] += q["outbox"]["failed"]
        totals["webhooks_pending"] += q["webhooks"]["pending"]
        totals["webhooks_failed"] += q["webhooks"]["failed"]
        totals["strategist_queued"] += q["strategist"]["queued"]
        totals["strategist_failed"] += q["strategist"]["failed"]
        if q["outbox"]["oldest"] and workspace.status == "active":
            oldest = min(oldest or q["outbox"]["oldest"], q["outbox"]["oldest"])
    age = int((timezone.now() - oldest).total_seconds()) if oldest else 0
    heartbeat = services.last_heartbeat()
    alerts = (JobAlert.objects.filter(resolved_at=None).values("source").annotate(count=Count("id"))
              .order_by("-count"))
    if heartbeat and (timezone.now() - heartbeat).total_seconds() < 300:
        worker = "ok"
    else:
        worker = "stalled" if heartbeat or age > 120 else "unknown"
    return {"worker": {"status": worker, "last_heartbeat": heartbeat.isoformat() if heartbeat else None, "oldest_pending_seconds": age},
            "queues": totals, "providers": {r["source"]: {"open_alerts": r["count"]} for r in alerts},
            "kill_switch": services.kill_switch_state()}


def failed_jobs(limit=200):
    """FR-ADM-06."""
    from apps.integrations import services as integrations
    from apps.strategist import services as strategist
    out = []
    for workspace in directory.workspaces():
        with workspace_context(workspace.id):
            events = [{"id": str(e.id), "kind": "outbox", "name": e.event_type, "error": e.last_error,
                       "attempts": e.attempts, "failed_at": e.failed_at}
                      for e in OutboxEvent.objects.filter(workspace_id=workspace.id,
                                                          failed_at__isnull=False)[:limit]]
            rows = events + integrations.failed_deliveries(workspace.id, limit) + strategist.failed_runs(
                workspace.id, limit)
        out += [{**r, "workspace_id": str(workspace.id), "workspace_name": workspace.name} for r in rows]
        if len(out) >= limit:
            break
    return sorted(out, key=lambda r: r["failed_at"] or timezone.now(), reverse=True)[:limit]


@transaction.atomic
def retry_job(job_id, kind, workspace_id, actor):
    from apps.integrations import services as integrations
    from apps.strategist import services as strategist
    workspace = get_workspace(workspace_id)
    if workspace.status != "active":
        raise RuleFailed("Reactivate the workspace before retrying its jobs.")
    with workspace_context(workspace.id):
        if kind == "outbox":
            found = OutboxEvent.objects.filter(id=job_id, workspace_id=workspace.id, failed_at__isnull=False) \
                .update(failed_at=None, attempts=0, available_at=timezone.now(), last_error="")
        elif kind == "webhook":
            found = integrations.requeue_delivery(workspace.id, job_id)
        elif kind == "strategist":
            found = strategist.requeue_run(workspace.id, job_id)
        else:
            raise Invalid("Unknown job kind.")
        if not found:
            raise NotFound("No failed job with that id.")
        _audit(workspace.id, actor, "platform.job.retried", {"kind": kind, "job_id": str(job_id)})


def alerts(open_only=True, limit=200):
    qs = JobAlert.objects.order_by("-created_at")
    qs = qs.filter(resolved_at=None) if open_only else qs
    return qs[:limit]


def resolve_alert(alert_id):
    if not JobAlert.objects.filter(id=alert_id, resolved_at=None).update(resolved_at=timezone.now()):
        raise NotFound()


def abuse_flags(status="open", limit=200):
    out = []
    for workspace in directory.workspaces():
        with workspace_context(workspace.id):
            qs = directory.abuse_flags().filter(workspace_id=workspace.id)
            qs = qs.filter(status=status) if status else qs
            out += [{"id": str(f.id), "workspace_id": str(workspace.id), "workspace_name": workspace.name,
                     "kind": f.kind, "detail": f.detail, "status": f.status, "created_at": f.created_at}
                    for f in qs[:limit]]
    return sorted(out, key=lambda r: r["created_at"], reverse=True)[:limit]


@transaction.atomic
def review_abuse_flag(flag_id, workspace_id, status, actor):
    workspace = get_workspace(workspace_id)
    with workspace_context(workspace.id):
        if not directory.abuse_flags().filter(id=flag_id, workspace_id=workspace.id).update(status=status):
            raise NotFound()
        _audit(workspace.id, actor, "platform.abuse_flag.reviewed", {"flag_id": str(flag_id), "status": status})
