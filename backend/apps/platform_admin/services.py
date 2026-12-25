"""KillSwitchService, feature flags and operational alerts."""
from django.core.cache import cache
from django.utils import timezone

from shared.db import platform_context

from .models import FeatureFlag, JobAlert, PlatformSetting

KILL = "kill_switch"


def kill_switch_active():
    """Read from the database every time: a stop must take effect immediately (FR-ADM-04)."""
    row = PlatformSetting.objects.filter(key=KILL).first()
    return bool(row and row.value.get("active"))


def set_kill_switch(active, reason, actor):
    from apps.audit.services import record
    PlatformSetting.objects.update_or_create(key=KILL, defaults={"value": {
        "active": bool(active), "reason": reason, "at": timezone.now().isoformat()}})
    record(None, actor, "platform.kill_switch.on" if active else "platform.kill_switch.off",
           metadata={"reason": reason}, actor_type="staff")


HEARTBEAT = "worker_heartbeat"


def record_heartbeat():
    """Stored in the database so the web process can see the worker process."""
    PlatformSetting.objects.update_or_create(key=HEARTBEAT, defaults={"value": {}})


def last_heartbeat():
    row = PlatformSetting.objects.filter(key=HEARTBEAT).first()
    return row.updated_at if row else None


def kill_switch_state():
    row = PlatformSetting.objects.filter(key=KILL).first()
    return row.value if row else {"active": False, "reason": ""}


def feature_enabled(workspace, key, default=True):
    def load():
        row = FeatureFlag.objects.filter(workspace_id=workspace.id, key=key).first()
        return default if row is None else row.enabled
    return cache.get_or_set(f"flag:{workspace.id}:{key}:{default}", load, 15)


def alert(workspace_id, source, message):
    """One open alert per identical failure: a broken provider must not flood the console."""
    with platform_context():
        row = JobAlert.objects.filter(workspace_id=workspace_id, source=source, message=message[:500],
                                      resolved_at__isnull=True).first()
        return row or JobAlert.objects.create(workspace_id=workspace_id, source=source, message=message[:500])


def is_staff(user):
    staff = getattr(user, "staff", None) if user.is_authenticated else None
    return bool(staff and staff.status == "active")


def is_admin(user):
    return is_staff(user) and user.staff.staff_role == "admin"


# ---- flags and per-workspace settings -------------------------------------------------------------
def set_feature(workspace, key, enabled):
    FeatureFlag.objects.update_or_create(workspace_id=workspace.id, key=key, defaults={"enabled": bool(enabled)})
    cache.delete_many([f"flag:{workspace.id}:{key}:True", f"flag:{workspace.id}:{key}:False"])


def feature_flags(workspace_id=None):
    qs = FeatureFlag.objects.order_by("key", "workspace_id")
    qs = qs.filter(workspace_id=workspace_id) if workspace_id else qs
    return [{"workspace_id": str(f.workspace_id), "key": f.key, "enabled": f.enabled} for f in qs]


def get_setting(key, default=None):
    row = PlatformSetting.objects.filter(key=key).first()
    return row.value if row else (default if default is not None else {})


def set_setting(key, value):
    PlatformSetting.objects.update_or_create(key=key, defaults={"value": value})
