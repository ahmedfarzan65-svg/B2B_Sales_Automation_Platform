"""SuppressionService (FR-CMP-01/03/10/11). Checked immediately before every send."""
from django.core import signing

from shared import outbox
from shared.db import platform_context

from .models import GlobalDomainBlock, SuppressionEntry

SALT = "unsubscribe"


def normalize(email):
    return (email or "").strip().lower()


def suppression_reason(workspace_id, email):
    """None when the address may be contacted."""
    email = normalize(email)
    domain = email.rpartition("@")[2]
    parts = domain.split(".")
    if GlobalDomainBlock.objects.filter(domain__in=[".".join(parts[i:]) for i in range(len(parts) - 1)]).exists():
        return "domain_blocked"
    entry = (SuppressionEntry.objects.filter(email=email, workspace_id=workspace_id).first()
             or SuppressionEntry.objects.filter(email=email, workspace__isnull=True).first())
    return f"suppressed_{entry.reason}" if entry else None


def is_suppressed(workspace_id, email):
    return suppression_reason(workspace_id, email) is not None


def suppress(workspace, email, reason, source="", actor=None, request=None):
    """Idempotent. Emits `contact.suppressed` so every campaign stops at once."""
    from apps.audit.services import record
    email = normalize(email)
    entry, created = SuppressionEntry.objects.get_or_create(
        workspace_id=workspace.id, email=email, defaults={"reason": reason, "source": source})
    if created:
        record(workspace, actor, "suppression.added", entry, {"reason": reason, "source": source}, request)
        outbox.emit(workspace.id, "contact.suppressed", entry, {"email": email, "reason": reason})
    return entry


def unsuppress(workspace, entry, actor, request=None):
    """Only manual and imported entries may be removed; opt-outs and bounces are permanent."""
    from apps.audit.services import record
    from shared.errors import RuleFailed
    if entry.reason not in ("manual", "import"):
        raise RuleFailed("Opt-outs, bounces and complaints cannot be removed.")
    record(workspace, actor, "suppression.removed", entry, {"email": entry.email}, request)
    entry.delete()


def suppress_globally(email, reason, source):
    """Returns (entry, created)."""
    with platform_context():
        return SuppressionEntry.objects.get_or_create(workspace=None, email=normalize(email),
                                                      defaults={"reason": reason, "source": source})


def global_entries():
    """Addresses no workspace may email."""
    return SuppressionEntry.objects.filter(workspace__isnull=True).order_by("-created_at")


def add_global(email, actor, request=None):
    from apps.audit.services import record
    entry, created = suppress_globally(email, "manual", "platform_staff")
    if created:
        record(None, actor, "platform.address_suppressed", entry, {"entry_id": str(entry.id)}, request,
               actor_type="staff")
    return entry


def remove_global(entry_id, actor, request=None):
    """Only entries staff added by hand: an opt-out or complaint stays."""
    from apps.audit.services import record
    from shared.errors import NotFound, RuleFailed
    with platform_context():
        entry = global_entries().filter(id=entry_id).first()
        if entry is None:
            raise NotFound()
        if entry.reason != "manual":
            raise RuleFailed("Opt-outs, bounces and complaints cannot be removed.")
        record(None, actor, "platform.address_unsuppressed", entry, {"entry_id": str(entry.id)}, request,
               actor_type="staff")
        entry.delete()


def unsubscribe_token(workspace_id, email):
    return signing.dumps({"w": str(workspace_id), "e": normalize(email)}, salt=SALT, compress=True)


def read_unsubscribe_token(token):
    """Returns (workspace_id, email) or raises django.core.signing.BadSignature."""
    data = signing.loads(token, salt=SALT)
    return data["w"], data["e"]


def flag_abuse(workspace, kind, detail):
    """FR-CMP-08: one open flag per kind, updated in place."""
    from .models import AbuseFlag
    flag, _ = AbuseFlag.objects.update_or_create(workspace_id=workspace.id, kind=kind[:30], status="open",
                                                 defaults={"detail": detail})
    return flag


def export_tables(ws):
    """This module's part of the workspace data export (no secrets)."""
    from shared.export import rows

    from . import models as m
    return {
        "suppressions": rows(m.SuppressionEntry, ws, "email reason source"),
        "data_subject_requests": rows(m.DataSubjectRequest, ws, "contact_email kind status requested_by completed_at"),
    }
