"""OpenAPI description of API-key authentication (FR-INT-02)."""
from drf_spectacular.extensions import OpenApiAuthenticationExtension


class ApiKeyScheme(OpenApiAuthenticationExtension):
    target_class = "apps.integrations.auth.ApiKeyAuthentication"
    name = "ApiKey"

    def get_security_definition(self, auto_schema):
        return {"type": "http", "scheme": "bearer",
                "description": "Workspace API key: `Authorization: Bearer pf_<workspace>_<secret>`. Keys are "
                               "scoped to permission codes, work only on /api/v1/workspaces/{id}/ paths and are "
                               "rate limited (429 with Retry-After)."}
