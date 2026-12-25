from datetime import timedelta

from django.utils import timezone

from apps.platform_admin import console, services
from apps.platform_admin.models import PlatformSetting
from shared.scheduler import run_tick


def test_worker_status_follows_heartbeat(db):
    assert console.health()["worker"]["status"] == "unknown"
    run_tick()
    assert console.health()["worker"]["status"] == "ok"
    PlatformSetting.objects.filter(key=services.HEARTBEAT).update(updated_at=timezone.now() - timedelta(minutes=10))
    assert console.health()["worker"]["status"] == "stalled"
