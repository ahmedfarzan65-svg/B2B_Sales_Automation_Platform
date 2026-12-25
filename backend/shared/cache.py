"""Tenant-aware caching. Keys always carry the workspace id and a version that writes can bump."""
from django.core.cache import cache


def _version(workspace_id, group):
    return cache.get_or_set(f"ver:{workspace_id}:{group}", 1, None)


def remember(workspace_id, group, key, seconds, producer):
    full = f"ws:{workspace_id}:{group}:{_version(workspace_id, group)}:{key}"
    value = cache.get(full)
    if value is None:
        value = producer()
        cache.set(full, value, seconds)
    return value


def invalidate(workspace_id, group):
    try:
        cache.incr(f"ver:{workspace_id}:{group}")
    except ValueError:
        cache.set(f"ver:{workspace_id}:{group}", 2, None)
