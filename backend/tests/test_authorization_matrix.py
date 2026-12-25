"""NFR-SEC-03 / NFR-SEC-01: every route is walked, so a new endpoint cannot skip authorisation unnoticed."""
import re
import uuid

import pytest
from django.urls import URLResolver, get_resolver
from rest_framework.permissions import AllowAny
from rest_framework.test import APIClient

from shared import permissions
from shared.api import WorkspaceAccessMixin

pytestmark = pytest.mark.django_db

METHODS = ("get", "post", "put", "patch", "delete")
# Writes a viewer may make, and why. Adding to this list is a deliberate security decision.
VIEWER_WRITES = {
    "switch-context": "only records which workspace the session is looking at",
    "notifications": "marks the caller's own notifications as read",
    "analytics/dashboard": "saves the caller's own dashboard layout",
    "lookalikes": "read-only ranking",
    "companies/lookalikes": "read-only ranking",
    "templates/preview": "renders a preview without saving",
}
# Routes that are public by design, each protected by its own mechanism.
ANONYMOUS = {
    "auth/csrf", "auth/register", "auth/verify-email", "auth/resend-verification", "auth/login",
    "auth/password-reset", "auth/password-reset/confirm", "invitations/<str:token>", "openapi.json",
    "public/unsubscribe/<str:token>", "public/twilio/<uuid:ws_id>/inbound",
    "public/t/o/<str:token>.gif", "public/t/c/<str:token>", "mailboxes/oauth/callback",
}


def routes(patterns=None, prefix=""):
    for entry in patterns if patterns is not None else get_resolver().url_patterns:
        path = prefix + str(entry.pattern)
        if isinstance(entry, URLResolver):
            yield from routes(entry.url_patterns, path)
        elif path.startswith("api/v1/"):
            view = getattr(entry.callback, "cls", None) or getattr(entry.callback, "view_class", None)
            actions = getattr(entry.callback, "actions", None)
            methods = [m for m in METHODS if (m in actions if actions else hasattr(view, m))]
            yield path.removeprefix("api/v1/"), view, methods


def concrete(path, workspace_id=None):
    path = path.replace("<uuid:workspace_id>", str(workspace_id or uuid.uuid4()))
    path = re.sub(r"<uuid:\w+>", lambda _: str(uuid.uuid4()), path)
    return "/api/v1/" + re.sub(r"<\w+:\w+>", "x", path)


def workspace_routes():
    return [(p, v, m) for p, v, m in routes() if p.startswith("workspaces/<uuid:workspace_id>/")]


def test_every_workspace_route_uses_the_membership_gate():
    found = workspace_routes()
    assert len(found) > 100
    ungated = [p for p, view, _ in found if not issubclass(view, WorkspaceAccessMixin)]
    assert ungated == []


def test_outsiders_cannot_reach_any_workspace_route(owner, outsider):
    for path, _, methods in workspace_routes():
        for method in methods:
            response = getattr(outsider.client, method)(concrete(path, owner.workspace.id), {}, format="json")
            assert response.status_code == 404, f"{method.upper()} {path} gave {response.status_code}"


def test_viewers_cannot_write(owner, viewer):
    allowed = []
    for path, _, methods in workspace_routes():
        short = path.removeprefix("workspaces/<uuid:workspace_id>/")
        for method in methods:
            if method == "get" or short in VIEWER_WRITES:
                continue
            response = getattr(viewer.client, method)(concrete(path, owner.workspace.id), {}, format="json")
            if response.status_code != 403:
                allowed.append(f"{method.upper()} {short} -> {response.status_code}")
    assert allowed == [], "\n".join(allowed)


def test_anonymous_callers_reach_only_public_routes(db):
    client = APIClient()
    for path, view, methods in routes():
        if path.startswith("workspaces/<uuid:workspace_id>/") or path in ANONYMOUS:
            continue
        assert AllowAny not in getattr(view, "permission_classes", []), f"{path} is open to anyone"
        for method in methods:
            response = getattr(client, method)(concrete(path), {}, format="json")
            assert response.status_code in (401, 403), f"{method.upper()} {path} gave {response.status_code}"


def test_role_matrix_only_grows_with_rank():
    order = [permissions.MATRIX[r] for r in ("viewer", "member", "admin", "owner")]
    assert all(low < high for low, high in zip(order, order[1:]))


def test_openapi_describes_every_public_route():
    """FR-INT-02."""
    from drf_spectacular.generators import SchemaGenerator

    def norm(path):
        return re.sub(r"\{\w+\}|<\w+:\w+>", "*", path).strip("/")

    schema = SchemaGenerator().get_schema(public=True)
    described = {norm(p) for p in schema["paths"]}
    missing = [p for p, _, methods in routes() if methods and p != "openapi.json"
               and norm("api/v1/" + p) not in described]
    assert missing == []
