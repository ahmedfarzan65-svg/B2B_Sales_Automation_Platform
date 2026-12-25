"""EntitlementService and usage metering (FR-WS-07, FR-BIL-01, NFR-COST-02).

Meters: emails, enrichment_usd, ai_tokens. Period = current calendar month (UTC).
"""
from decimal import Decimal

from django.db import connection
from django.db.models import Sum
from django.utils import timezone

from shared.errors import RuleFailed

from .models import Plan, UsageLedgerEntry, WorkspaceEntitlement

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
