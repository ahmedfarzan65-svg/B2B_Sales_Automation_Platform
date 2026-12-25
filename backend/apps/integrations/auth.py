"""Workspace-scoped API keys: `Authorization: Bearer pf_<workspace-hex>_<secret>`."""
import uuid

from django.utils import timezone
from rest_framework import authentication, exceptions

from shared.crypto import hash_token
from shared.db import set_workspace
from shared.ratelimit import hit

from .models import APIKey


class ApiKeyAuthentication(authentication.BaseAuthentication):
    def authenticate(self, request):
        header = request.headers.get("Authorization", "")
        if not header.startswith("Bearer pf_"):
            return None
        raw = header[7:]
        try:
            workspace_id = uuid.UUID(raw.split("_")[1])
        except (IndexError, ValueError):
            raise exceptions.AuthenticationFailed("Invalid API key.")
        # A key speaks for one workspace only (FR-INT-01): never for its creator's account, other
        # workspaces or the platform console.
        root = f"/api/v1/workspaces/{workspace_id}"
        if request.path_info != root and not request.path_info.startswith(root + "/"):
            raise exceptions.AuthenticationFailed("API keys can only call their own workspace endpoints.")
        set_workspace(workspace_id)  # the key itself is tenant data; lookup is by secret hash
        key = APIKey.objects.select_related("created_by").filter(
            workspace_id=workspace_id, key_hash=hash_token(raw), revoked_at=None).first()
        if key is None or not key.created_by.is_active:
            raise exceptions.AuthenticationFailed("Invalid API key.")
        hit("apikey", str(key.id), key.rate_limit_per_minute, 60)  # FR-INT-03
        APIKey.objects.filter(id=key.id).update(last_used_at=timezone.now())
        request._request.api_key = key
        return key.created_by, key

    def authenticate_header(self, request):
        return "Bearer"
