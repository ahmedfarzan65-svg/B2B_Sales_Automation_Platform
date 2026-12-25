"""Plans, usage and sandbox checkout (FR-BIL-01..04)."""
import uuid

from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from shared.api import WorkspaceAPIView
from shared.errors import Invalid

from . import services

NOTICE = "Sandbox checkout: no card details are collected and nothing is charged."


class CheckoutIn(serializers.Serializer):
    plan_code = serializers.SlugField()
    idempotency_key = serializers.CharField(max_length=80, required=False)


def plan_data(p):
    return {"code": p.code, "name": p.name, "price_monthly": str(p.price_monthly), "entitlements": p.entitlements}


def session_data(s):
    return {"id": str(s.id), "status": s.status, "plan": plan_data(s.plan), "sandbox": True, "notice": NOTICE,
            "created_at": s.created_at}


class Plans(APIView):
    def get(self, request):
        return Response([plan_data(p) for p in services.plans()])


class Usage(WorkspaceAPIView):
    action_permissions = {"GET": "usage.read"}

    def get(self, request, workspace_id):
        data = services.usage_summary(request.workspace)
        for row in data["meters"]:
            row["remaining"] = max(row["limit"] - row["used"], 0)
            row["percent"] = round(row["used"] * 100 / row["limit"], 1) if row["limit"] else 0
        ent = services.entitlement(request.workspace)
        data["limits"] = ent.limits if ent else {}
        return Response(data)


class Checkout(WorkspaceAPIView):
    action_permissions = {"POST": "billing.manage"}

    @extend_schema(request=CheckoutIn)
    def post(self, request, workspace_id):
        s = CheckoutIn(data=request.data)
        s.is_valid(raise_exception=True)
        key = s.validated_data.get("idempotency_key") or request.headers.get("Idempotency-Key") or uuid.uuid4().hex
        if len(key) > 80:
            raise Invalid("The idempotency key is too long.")
        session = services.start_checkout(request.workspace, s.validated_data["plan_code"], key, request.user)
        return Response(session_data(session), status=201)


class CheckoutAction(WorkspaceAPIView):
    action_permissions = {"POST": "billing.manage"}

    @extend_schema(request=None)
    def post(self, request, workspace_id, session_id, action):
        if action == "complete":
            session = services.complete_checkout(request.workspace, session_id, request.user)
        elif action == "cancel":
            session = services.cancel_checkout(request.workspace, session_id)
        else:
            raise Invalid("Unknown checkout action.")
        return Response(session_data(session))
