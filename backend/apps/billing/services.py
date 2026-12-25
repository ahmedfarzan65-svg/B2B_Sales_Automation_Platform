"""EntitlementService and usage metering (FR-WS-07, FR-BIL-01, NFR-COST-02).

Meters: emails, enrichment_usd, ai_tokens. Period = current calendar month (UTC).
"""
from decimal import Decimal

from django.db import connection, transaction
from django.db.models import Sum
from django.utils import timezone

from shared.errors import Conflict, Invalid, NotFound, RuleFailed

from .models import CheckoutSession, Plan, UsageLedgerEntry, WorkspaceEntitlement

METERS = ("emails", "enrichment_usd", "ai_tokens")


def assign_default_plan(workspace):
    plan = Plan.objects.get(code="free")
    return WorkspaceEntitlement.objects.create(workspace=workspace, plan=plan, limits=plan.entitlements)


def entitlement(workspace):
    return (WorkspaceEntitlement.objects.select_related("plan")
            .filter(workspace_id=workspace.id, ends_at=None).first())


def limit(workspace, key):
    ent = entitlement(workspace)
    return ent.limits.get(key) if ent else 0


def period_start():
    return timezone.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def used(workspace, meter):
    total = UsageLedgerEntry.objects.filter(workspace_id=workspace.id, meter=meter,
                                            created_at__gte=period_start()).aggregate(t=Sum("quantity"))["t"]
    return total or Decimal(0)


def used_since(workspace, meter, since):
    total = UsageLedgerEntry.objects.filter(workspace_id=workspace.id, meter=meter,
                                            created_at__gte=since).aggregate(t=Sum("quantity"))["t"]
    return total or Decimal(0)


def lock_meter(workspace, meter):
    """Serialise check-then-spend for one workspace+meter until the transaction ends."""
    with connection.cursor() as cur:
        cur.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", [f"{workspace.id}:{meter}"])


def remaining(workspace, meter):
    cap = limit(workspace, meter)
    return max(Decimal(str(cap or 0)) - used(workspace, meter), Decimal(0))


def check_cap(workspace, meter, quantity):
    lock_meter(workspace, meter)
    if Decimal(str(quantity)) > remaining(workspace, meter):
        raise RuleFailed(f"This would exceed the workspace's monthly {meter.replace('_', ' ')} cap.",
                         code="cap_reached")


def record_usage(workspace, meter, quantity, source_type, source_id="", key=None):
    """Idempotent per key."""
    assert meter in METERS
    entry, _ = UsageLedgerEntry.objects.get_or_create(
        workspace_id=workspace.id, idempotency_key=key or f"{source_type}:{source_id}:{meter}",
        defaults={"meter": meter, "quantity": Decimal(str(quantity)), "source_type": source_type,
                  "source_id": str(source_id)})
    return entry


def usage_summary(workspace):
    ent = entitlement(workspace)
    return {"plan": ent.plan.code if ent else None, "plan_name": ent.plan.name if ent else None,
            "period_start": period_start().isoformat(),
            "meters": [{"meter": m, "used": float(used(workspace, m)),
                        "limit": float((ent.limits.get(m) if ent else 0) or 0)} for m in METERS]}


# ---- sandbox checkout (FR-BIL-02, FR-BIL-04) -----------------------------------------------------
def plans():
    return Plan.objects.filter(active=True).order_by("price_monthly")


@transaction.atomic
def start_checkout(workspace, plan_code, idempotency_key, actor):
    """No card data is accepted and nothing is charged. Repeating a key returns the same session."""
    plan = Plan.objects.filter(code=plan_code, active=True).first()
    if plan is None:
        raise Invalid("That plan does not exist.")
    session, created = CheckoutSession.objects.get_or_create(
        workspace_id=workspace.id, idempotency_key=idempotency_key,
        defaults={"plan": plan, "created_by": actor})
    if not created and session.plan_id != plan.id:
        raise Conflict("That idempotency key was used for a different plan.")
    return session


def _checkout(workspace, session_id):
    session = (CheckoutSession.objects.select_for_update()
               .filter(workspace_id=workspace.id, id=session_id).first())
    if session is None:
        raise NotFound()
    return session


@transaction.atomic
def complete_checkout(workspace, session_id, actor):
    """Swap the current entitlement for the chosen plan. Usage already recorded this month still counts."""
    from apps.audit.services import record
    from apps.tenancy.services import member_ids
    session = _checkout(workspace, session_id)
    if session.status == "completed":
        return session
    if session.status != "open":
        raise Conflict("This checkout session is closed.")
    plan = session.plan
    seats = plan.entitlements.get("members")
    if seats and len(member_ids(workspace.id)) > seats:
        raise RuleFailed(f"The {plan.name} plan allows {seats} members. Remove members before downgrading.")
    current = (WorkspaceEntitlement.objects.select_for_update()
               .filter(workspace_id=workspace.id, ends_at=None).first())
    previous = current.plan.code if current else None
    if previous != plan.code:
        if current:
            current.ends_at = timezone.now()
            current.save(update_fields=["ends_at"])
        WorkspaceEntitlement.objects.create(workspace_id=workspace.id, plan=plan, limits=plan.entitlements)
    session.status = "completed"
    session.save(update_fields=["status"])
    record(workspace, actor, "billing.plan_changed", session, {"from": previous, "to": plan.code,
                                                              "sandbox": True})
    return session


@transaction.atomic
def cancel_checkout(workspace, session_id):
    session = _checkout(workspace, session_id)
    if session.status != "open":
        raise Conflict("This checkout session is closed.")
    session.status = "cancelled"
    session.save(update_fields=["status"])
    return session


def export_tables(ws):
    """This module's part of the workspace data export (no secrets)."""
    from shared.export import rows

    from . import models as m
    return {
        "usage_ledger": rows(m.UsageLedgerEntry, ws, "meter quantity source_type source_id"),
    }
