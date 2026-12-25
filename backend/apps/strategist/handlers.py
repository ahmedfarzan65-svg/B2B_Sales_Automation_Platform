"""Worker jobs: queued runs, weekly audit and anomaly triggers (FR-AI-01)."""
from shared.scheduler import every_tick, hourly

from . import services


@every_tick
def run_strategist(workspace):
    return services.process_queued(workspace)


@hourly
def weekly_audit(workspace):
    return services.weekly_audit(workspace)


@hourly
def anomaly_watch(workspace):
    return services.detect_anomaly(workspace)
