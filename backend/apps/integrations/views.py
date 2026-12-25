"""API keys, webhooks, REST hooks and HubSpot (FR-INT-01..06)."""
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response

from apps.audit.services import record
from shared.api import WorkspaceAPIView, page
from shared.errors import Forbidden

from . import hubspot, mcp, services
from . import serializers as s
from .models import APIKey, WebhookDelivery, WebhookEndpoint

MANAGE = {m: "integrations.manage" for m in ("GET", "POST", "PATCH", "DELETE")}


class Base(WorkspaceAPIView):
    action_permissions = MANAGE

    def data(self, cls):
        ser = cls(data=self.request.data)
        ser.is_valid(raise_exception=True)
        return ser.validated_data


class HumanOnly(Base):
    """Keys cannot mint or manage keys."""

    def check_permissions(self, request):
        super().check_permissions(request)
        if getattr(request, "api_key", None) is not None:
            raise Forbidden("Sign in to manage API keys.")


class APIKeys(HumanOnly):
    def get(self, request, workspace_id):
        return page(self, APIKey.objects.filter(workspace_id=request.workspace.id, revoked_at=None)
                    .order_by("-created_at"), s.APIKeySerializer)

    @extend_schema(request=s.APIKeyIn)
    def post(self, request, workspace_id):
        key, raw = services.create_key(request.workspace, request.user, request.membership.role,
                                       **self.data(s.APIKeyIn))
        return Response({**s.APIKeySerializer(key).data, "key": raw}, status=201)


class APIKeyScopes(HumanOnly):
    def get(self, request, workspace_id):
        from shared import permissions
        return Response(sorted(c for c in services.GRANTABLE if permissions.has(request.membership.role, c)))


class APIKeyDetail(HumanOnly):
    def delete(self, request, workspace_id, key_id):
        services.revoke_key(request.workspace, key_id, request.user)
        return Response(status=204)


class APIKeyRotate(HumanOnly):
    @extend_schema(request=None)
    def post(self, request, workspace_id, key_id):
        key, raw = services.rotate_key(request.workspace, key_id, request.user, request.membership.role)
        return Response({**s.APIKeySerializer(key).data, "key": raw}, status=201)


class Webhooks(Base):
    def get(self, request, workspace_id):
        return page(self, WebhookEndpoint.objects.filter(workspace_id=request.workspace.id)
                    .order_by("-created_at"), s.EndpointSerializer)

    @extend_schema(request=s.EndpointIn)
    def post(self, request, workspace_id):
        endpoint, secret = services.create_endpoint(request.workspace, request.user, **self.data(s.EndpointIn))
        return Response({**s.EndpointSerializer(endpoint).data, "secret": secret}, status=201)


class WebhookDetail(Base):
    @extend_schema(request=s.EndpointPatch)
    def patch(self, request, workspace_id, endpoint_id):
        endpoint = services.get_endpoint(request.workspace, endpoint_id)
        for field, value in self.data(s.EndpointPatch).items():
            setattr(endpoint, field, value)
        endpoint.save()
        return Response(s.EndpointSerializer(endpoint).data)

    def delete(self, request, workspace_id, endpoint_id):
        services.delete_endpoint(request.workspace, endpoint_id, request.user)
        return Response(status=204)


class WebhookSecret(Base):
    @extend_schema(request=None)
    def post(self, request, workspace_id, endpoint_id):
        return Response({"secret": services.rotate_secret(request.workspace, endpoint_id, request.user)})


class Deliveries(Base):
    def get(self, request, workspace_id, endpoint_id):
        services.get_endpoint(request.workspace, endpoint_id)
        qs = WebhookDelivery.objects.filter(workspace_id=request.workspace.id, endpoint_id=endpoint_id)
        if request.query_params.get("status"):
            qs = qs.filter(status=request.query_params["status"])
        return page(self, qs.order_by("-created_at"), s.DeliverySerializer)


class Redeliver(Base):
    @extend_schema(request=None)
    def post(self, request, workspace_id, delivery_id):
        from shared.errors import NotFound
        if not services.requeue_delivery(request.workspace.id, delivery_id):
            raise NotFound("No failed delivery with that id.")
        record(request.workspace, request.user, "webhook.redelivered",
               metadata={"delivery_id": str(delivery_id)}, request=request)
        return Response({"id": str(delivery_id), "status": "pending"}, status=202)


class TestEndpoint(Base):
    @extend_schema(request=s.TestIn)
    def post(self, request, workspace_id):
        return Response(services.test_endpoint(request.workspace, self.data(s.TestIn)["endpoint_id"]))


class Hooks(Base):
    """REST-hook subscribe/unsubscribe, the shape Zapier and n8n expect."""

    @extend_schema(request=s.HookIn)
    def post(self, request, workspace_id):
        d = self.data(s.HookIn)
        endpoint, secret = services.create_endpoint(request.workspace, request.user, url=d["target_url"],
                                                    event_types=[d["event"]])
        return Response({"id": str(endpoint.id), "secret": secret}, status=201)


class HookDetail(Base):
    def delete(self, request, workspace_id, endpoint_id):
        services.delete_endpoint(request.workspace, endpoint_id, request.user)
        return Response(status=204)


class HookSample(Base):
    def get(self, request, workspace_id, event):
        return Response(services.sample_payload(event))


class HubSpot(Base):
    def get(self, request, workspace_id):
        return Response(hubspot.status(request.workspace))

    @extend_schema(request=None)
    def post(self, request, workspace_id):
        from shared.ratelimit import hit
        hit("hubspot-sync", str(request.workspace.id), 10, 3600)
        return Response(hubspot.sync(request.workspace, request.user))


class MCPServer(WorkspaceAPIView):
    """Read-only MCP endpoint for AI agents. API keys only: a browser session is refused."""
    action_permissions = {"POST": "workspace.read"}
    renderer_classes = [JSONRenderer]  # plain JSON-RPC, not the API envelope

    @extend_schema(request=OpenApiTypes.OBJECT, responses=OpenApiTypes.OBJECT)
    def post(self, request, workspace_id):
        key = getattr(request, "api_key", None)
        if key is None:
            raise Forbidden("The MCP server is called with a workspace API key.")

        def allowed(scope):
            return scope in key.scopes and request.membership.can(scope)

        message = request.data
        if not isinstance(message, dict) or not isinstance(message.get("method"), str):
            return Response({"jsonrpc": "2.0", "id": None,
                             "error": {"code": -32600, "message": "Send one JSON-RPC request."}}, status=400)
        if "id" not in message:  # a notification expects no answer
            return Response(status=202)
        params = message.get("params") if isinstance(message.get("params"), dict) else {}
        reply = {"jsonrpc": "2.0", "id": message["id"]}
        try:
            reply["result"] = mcp.handle(request.workspace, allowed, message["method"], params)
        except mcp.RPCError as exc:
            reply["error"] = {"code": exc.code, "message": exc.message}
        return Response(reply)
