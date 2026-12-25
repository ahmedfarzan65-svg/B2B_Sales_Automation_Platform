"""One tick of background work. Used by Celery beat and by `manage.py run_worker`.

Apps add work in `handlers.py` with `@every_tick` / `@hourly`: fn(workspace) -> int,
called inside that workspace's RLS context.
"""
import logging

from django.core.cache import cache
from django.utils import timezone
from django.utils.module_loading import autodiscover_modules

from .db import workspace_context
from .outbox import dispatch_pending

log = logging.getLogger("worker")
_tick, _hourly = [], []


def every_tick(fn):
    _tick.append(fn)
    return fn


def hourly(fn):
    _hourly.append(fn)
    return fn


def _run(jobs, outbox):
    from apps.tenancy.services import active_workspaces
    autodiscover_modules("handlers")
    totals = {}
    for workspace in active_workspaces():
        if outbox:
            try:
                with workspace_context(workspace.id):
                    totals["outbox"] = totals.get("outbox", 0) + dispatch_pending(workspace.id)
            except Exception:
                log.exception("outbox dispatch failed for %s", workspace.id)
        for job in jobs:
            name = f"{job.__module__}.{job.__name__}"
            try:
                with workspace_context(workspace.id):
                    totals[name] = totals.get(name, 0) + (job(workspace) or 0)
            except Exception:
                log.exception("job %s failed for %s", name, workspace.id)
    return totals


def run_tick():
    cache.set("worker:heartbeat", timezone.now().isoformat(), 300)
    return _run(_tick, outbox=True)


def run_housekeeping():
    return _run(_hourly, outbox=False)
