import time

from django.core.cache import cache

from .errors import RateLimited


def hit(scope: str, ident: str, limit: int, window: int):
    """Fixed-window limiter backed by the shared cache. Raises RateLimited."""
    now = int(time.time())
    key = f"rl:{scope}:{ident}:{now // window}"
    cache.add(key, 0, window + 1)
    try:
        count = cache.incr(key)
    except ValueError:
        cache.set(key, 1, window + 1)
        count = 1
    if count > limit:
        raise RateLimited(retry_after=window - now % window)


def client_ip(request):
    return request.META.get("REMOTE_ADDR", "unknown")
