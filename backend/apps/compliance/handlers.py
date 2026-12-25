"""Hourly retention sweep (FR-CMP-07)."""
from shared.scheduler import hourly

from .privacy import apply_retention


@hourly
def retention(workspace):
    return apply_retention(workspace)
