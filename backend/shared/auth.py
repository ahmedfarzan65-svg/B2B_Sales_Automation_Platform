import time

from django.conf import settings
from django.contrib.auth import logout
from rest_framework.authentication import SessionAuthentication


class CookieSessionAuthentication(SessionAuthentication):
    """HttpOnly cookie session + CSRF, with idle expiry. Returns 401 (not 403) when anonymous."""

    def authenticate(self, request):
        result = super().authenticate(request)
        if result:
            session = request._request.session
            now = int(time.time())
            last = session.get("last_seen", now)
            if now - last > settings.SESSION_IDLE_TIMEOUT:
                logout(request._request)
                return None
            if now - last > 60 or "last_seen" not in session:
                session["last_seen"] = now
        return result

    def authenticate_header(self, request):
        return "Session"
