import pytest
from django.core.cache import cache
from django.utils import timezone
from rest_framework.test import APIClient

PASSWORD = "Str0ng-Passphrase!"


@pytest.fixture(autouse=True)
def _clean(settings):
    cache.clear()
    settings.MAILERS = {"default": {"BACKEND": "django.core.mail.backends.locmem.EmailBackend"}}
    yield


class Actor:
    """A verified user with an authenticated client and (optionally) a workspace."""

    def __init__(self, user, workspace=None):
        self.user, self.workspace = user, workspace
        self.client = APIClient()
        self.client.force_login(user)

    def url(self, path, workspace=None):
        ws = workspace or self.workspace
        return f"/api/v1/workspaces/{ws.id}/{path}"

    def get(self, path, **kw):
        return self.client.get(self.url(path), kw or None)

    def post(self, path, data=None):
        return self.client.post(self.url(path), data or {}, format="json")

    def patch(self, path, data=None):
        return self.client.patch(self.url(path), data or {}, format="json")

    def delete(self, path, data=None):
        return self.client.delete(self.url(path), data or {}, format="json")

    def ctx(self):
        """RLS context for touching tenant models directly in a test."""
        from shared.db import workspace_context
        return workspace_context(self.workspace.id)


@pytest.fixture
def make_actor(db):
    from apps.accounts.models import User
    from apps.tenancy.models import WorkspaceMembership
    from apps.tenancy.services import create_workspace
    counter = {"n": 0}

    def factory(name=None, *, workspace=None, role="owner"):
        counter["n"] += 1
        name = name or f"user{counter['n']}"
        user = User.objects.create_user(f"{name}@example.test", PASSWORD, full_name=name.title(),
                                        email_verified_at=timezone.now())
        if workspace is None:
            workspace = create_workspace(user, name=f"{name} workspace")
        else:
            WorkspaceMembership.objects.create(workspace=workspace, user=user, role=role)
        return Actor(user, workspace)

    return factory


@pytest.fixture
def owner(make_actor):
    return make_actor("olivia")


@pytest.fixture
def outsider(make_actor):
    return make_actor("mallory")


@pytest.fixture
def viewer(make_actor, owner):
    return make_actor("victor", workspace=owner.workspace, role="viewer")


@pytest.fixture
def member(make_actor, owner):
    return make_actor("mira", workspace=owner.workspace, role="member")
