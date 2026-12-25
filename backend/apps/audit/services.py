"""AuditWriter / AuditQueryService (FR-WS-06, FR-CMP-09)."""
import logging

from shared.crypto import hash_token
from shared.db import platform_context

from .models import AuditEvent

security = logging.getLogger("security")


def record(workspace, actor, action, target=None, metadata=None, request=None, actor_type=None):
    """workspace may be a Workspace, an id, or None (platform / identity events)."""
    workspace_id = getattr(workspace, "id", workspace)
    actor = actor if getattr(actor, "is_authenticated", False) else None
    if actor_type is None:
        actor_type = "user" if actor else "system"
        if request is not None and getattr(request, "api_key", None):
            actor_type = "api_key"
    fields = dict(
        workspace_id=workspace_id, actor=actor, actor_type=actor_type, action=action,
        target_type=type(target).__name__ if target is not None else "",
        target_id=str(getattr(target, "id", "") or ""), metadata=metadata or {},
        ip_hash=hash_token(request.META.get("REMOTE_ADDR", ""))[:32] if request is not None else "")
    security.info("audit action=%s ws=%s actor=%s", action, workspace_id, getattr(actor, "id", None))
    if workspace_id is None:
        with platform_context():
            return AuditEvent.objects.create(**fields)
    return AuditEvent.objects.create(**fields)


def query(workspace, action=None):
    qs = AuditEvent.objects.filter(workspace_id=workspace.id).select_related("actor")
    return qs.filter(action__startswith=action) if action else qs


def export_tables(ws):
    """This module's part of the workspace data export (no secrets)."""
    from shared.export import rows

    from . import models as m
    return {
        "audit_events": rows(m.AuditEvent, ws, "actor actor_type action target_type target_id metadata"),
    }
