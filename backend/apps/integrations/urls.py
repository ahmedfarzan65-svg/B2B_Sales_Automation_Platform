from django.urls import path

from . import schema  # noqa: F401  (registers the OpenAPI auth scheme)
from . import views as v

urlpatterns = []

workspace_urlpatterns = [
    path("api-keys", v.APIKeys.as_view()),
    path("api-keys/scopes", v.APIKeyScopes.as_view()),
    path("api-keys/<uuid:key_id>", v.APIKeyDetail.as_view()),
    path("api-keys/<uuid:key_id>/rotate", v.APIKeyRotate.as_view()),
    path("webhooks", v.Webhooks.as_view()),
    path("webhooks/<uuid:endpoint_id>", v.WebhookDetail.as_view()),
    path("webhooks/<uuid:endpoint_id>/rotate-secret", v.WebhookSecret.as_view()),
    path("webhooks/<uuid:endpoint_id>/deliveries", v.Deliveries.as_view()),
    path("webhook-deliveries/<uuid:delivery_id>/redeliver", v.Redeliver.as_view()),
    path("webhook-endpoints/test", v.TestEndpoint.as_view()),
    path("hooks", v.Hooks.as_view()),
    path("hooks/<uuid:endpoint_id>", v.HookDetail.as_view()),
    path("hooks/sample/<str:event>", v.HookSample.as_view()),
    path("integrations/hubspot", v.HubSpot.as_view()),
    path("mcp", v.MCPServer.as_view()),
]
