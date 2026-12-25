"""Transactional outbox. `emit` inside the business transaction; handlers run in the worker.

Handlers must be idempotent: register with `@on("event.type")` in an app's `handlers.py`.
"""
import logging
from collections import defaultdict
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from .models import OutboxEvent

log = logging.getLogger("worker")
_handlers = defaultdict(list)
MAX_ATTEMPTS = 6


def on(event_type):
    def wrap(fn):
        _handlers[event_type].append(fn)
        return fn
    return wrap


def emit(workspace_id, event_type, aggregate, payload=None):
    return OutboxEvent.objects.create(
        workspace_id=workspace_id, event_type=event_type, aggregate_type=type(aggregate).__name__,
        aggregate_id=aggregate.id, payload=payload or {})


def dispatch_pending(workspace_id, limit=100):
    """Call inside workspace_context. Each event commits or retries on its own savepoint."""
    done = 0
    rows = (OutboxEvent.objects.select_for_update(skip_locked=True)
            .filter(workspace_id=workspace_id, published_at=None, failed_at=None,
                    available_at__lte=timezone.now()).order_by("created_at")[:limit])
    for event in list(rows):
        try:
            with transaction.atomic():
                for handler in _handlers.get(event.event_type, []):
                    handler(event)
            event.published_at = timezone.now()
            done += 1
        except Exception as exc:  # retried with backoff, then dead-lettered
            event.attempts += 1
            event.last_error = f"{type(exc).__name__}: {exc}"[:500]
            event.available_at = timezone.now() + timedelta(seconds=30 * 2 ** event.attempts)
            if event.attempts >= MAX_ATTEMPTS:
                event.failed_at = timezone.now()
            log.exception("outbox %s failed", event.event_type)
        event.save(update_fields=["published_at", "attempts", "last_error", "available_at", "failed_at"])
    return done
