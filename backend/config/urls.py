"""All routes live under /api/v1. Each app contributes a `urls.py` with `urlpatterns`
(global routes) and/or `workspace_urlpatterns` (mounted under /workspaces/<uuid:workspace_id>/)."""
from importlib import import_module
from importlib.util import find_spec
from os import environ

from django.apps import apps
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView

from shared import ops

global_patterns, workspace_patterns = [], []
# Test-only filter so one module can be tested while another is mid-edit.
only = environ.get("PF_URL_APPS")
for config in apps.get_app_configs():
    if only and config.label not in only.split(","):
        continue
    if config.name.startswith("apps.") and find_spec(f"{config.name}.urls"):
        module = import_module(f"{config.name}.urls")
        global_patterns += getattr(module, "urlpatterns", [])
        workspace_patterns += getattr(module, "workspace_urlpatterns", [])

api = global_patterns + [
    path("workspaces/<uuid:workspace_id>/", include(workspace_patterns)),
    path("openapi.json", SpectacularAPIView.as_view(permission_classes=[], authentication_classes=[]),
         name="openapi"),
]

urlpatterns = [
    path("api/v1/", include(api)),
    path("healthz", ops.healthz),
    path("readyz", ops.readyz),
    path("metrics", ops.metrics),
]
