import time

from django.conf import settings
from django.contrib.auth import logout
from rest_framework.authentication import SessionAuthentication


MIN_IDLE_SECONDS = 300  # the smallest value a workspace may choose; shorter gaps need no lookup


def _idle_limit(user):
    """FR-WS-12: each workspace configures its own limit; the platform value covers users without one."""
    from apps.tenancy.services import idle_timeout_seconds
    return idle_timeout_seconds(user) or settings.SESSION_IDLE_TIMEOUT


class CookieSessionAuthentication(SessionAuthentication):
    """HttpOnly cookie session + CSRF, with idle expiry. Returns 401 (not 403) when anonymous."""

    def authenticate(self, request):
        result = super().authenticate(request)
        if result:
            session = request._request.session
            now = int(time.time())
            last = session.get("last_seen", now)
            if now - last > MIN_IDLE_SECONDS and now - last > _idle_limit(result[0]):
                logout(request._request)
                return None
            if now - last > 60 or "last_seen" not in session:
                session["last_seen"] = now
        return result

    def authenticate_header(self, request):
        return "Session"
