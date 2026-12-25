import logging
import time
import uuid

from django.conf import settings
from prometheus_client import Counter, Histogram

from .logs import request_id_var

log = logging.getLogger("http")
REQUESTS = Counter("http_requests_total", "HTTP requests", ["method", "status"])
LATENCY = Histogram("http_request_seconds", "Request latency", ["method"])


class RequestContextMiddleware:
    """Request id, access log, metrics and API security headers."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.request_id = uuid.uuid4().hex
        token = request_id_var.set(request.request_id)
        start = time.perf_counter()
        try:
            response = self.get_response(request)
        finally:
            request_id_var.reset(token)
        elapsed = time.perf_counter() - start
        REQUESTS.labels(request.method, response.status_code).inc()
        LATENCY.labels(request.method).observe(elapsed)
        response["X-Request-ID"] = request.request_id
        response["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
        response["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        if request.path.startswith("/api/") and not response.has_header("Cache-Control"):
            response["Cache-Control"] = "no-store"
        if settings.DEBUG:
            response["Server-Timing"] = f"app;dur={elapsed * 1000:.1f}"
        log.info("%s %s %s %.0fms", request.method, request.path, response.status_code, elapsed * 1000)
        return response
