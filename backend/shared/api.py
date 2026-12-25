"""Envelope, pagination, errors and the workspace-scoped view base classes."""
import logging

from django.core.exceptions import PermissionDenied, ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.http import Http404
from rest_framework import exceptions, generics, mixins, viewsets
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView, set_rollback

from . import errors, permissions
from .db import set_workspace
from .pagination import Pagination

log = logging.getLogger("api")


_CODES = {401: "authentication_required", 403: "permission_denied", 404: "resource_not_found",
          405: "method_not_allowed", 429: "rate_limited"}


def exception_handler(exc, context):
    if isinstance(exc, Http404):
        exc = errors.NotFound()
    elif isinstance(exc, PermissionDenied):
        exc = errors.Forbidden()
    elif isinstance(exc, DjangoValidationError):
        exc = errors.Invalid("; ".join(exc.messages))
    elif isinstance(exc, IntegrityError):
        log.warning("integrity error: %s", str(exc).splitlines()[0])
        exc = errors.Conflict()
    if not isinstance(exc, exceptions.APIException):
        log.exception("unhandled error")
        set_rollback()
        return Response({"code": "internal_error", "message": "Something went wrong on our side."}, status=500)

    fields = getattr(exc, "fields", None)
    if isinstance(exc, exceptions.ValidationError):
        code, message, fields = "validation_error", "Check the highlighted fields.", exc.detail
        if isinstance(fields, list):
            message, fields = " ".join(str(f) for f in fields), None
    else:
        code = getattr(exc, "code", None) or _CODES.get(exc.status_code, "validation_error")
        message = str(exc.detail)
    headers = {}
    if getattr(exc, "wait", None):
        headers["Retry-After"] = str(int(exc.wait))
    status = exc.status_code
    if isinstance(exc, (exceptions.NotAuthenticated, exceptions.AuthenticationFailed)):
        status, code = 401, "authentication_required"
    set_rollback()
    body = {"code": code, "message": message}
    if fields:
        body["fields"] = fields
    return Response(body, status=status, headers=headers)


class Membership:
    def __init__(self, workspace, role):
        self.workspace, self.role = workspace, role

    def can(self, code):
        return permissions.has(self.role, code)


class WorkspaceAccessMixin:
    """Authorises the caller for `workspace_id` in the URL and sets the RLS context.

    Set `read_permission` / `write_permission`, or `action_permissions = {action_or_METHOD: code}`.
    Every view using this is deny-by-default: a missing permission code is a programming error.
    """
    permission_classes = [IsAuthenticated]
    read_permission = None
    write_permission = None
    action_permissions = {}

    def check_permissions(self, request):
        super().check_permissions(request)
        from apps.tenancy.services import resolve_membership  # tenancy owns membership rules
        membership = resolve_membership(request, self.kwargs["workspace_id"])
        code = (self.action_permissions.get(getattr(self, "action", None))
                or self.action_permissions.get(request.method)
                or (self.read_permission if request.method in ("GET", "HEAD", "OPTIONS") else self.write_permission))
        if code is None:
            raise errors.Forbidden()
        if not membership.can(code):
            raise errors.Forbidden()
        api_key = getattr(request, "api_key", None)
        if api_key is not None and code not in api_key.scopes:
            raise errors.Forbidden("This API key does not have the required scope.")
        set_workspace(membership.workspace.id)
        request.membership = membership
        request.workspace = membership.workspace


class WorkspaceAPIView(WorkspaceAccessMixin, APIView):
    pass


class WorkspaceGenericAPIView(WorkspaceAccessMixin, generics.GenericAPIView):
    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return super().get_queryset().none()
        return super().get_queryset().filter(workspace_id=self.request.workspace.id)


class WorkspaceViewSet(WorkspaceAccessMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin,
                       mixins.CreateModelMixin, mixins.UpdateModelMixin, mixins.DestroyModelMixin,
                       viewsets.GenericViewSet):
    """CRUD scoped to the active workspace, with audit events on writes."""
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]
    audit_name = None

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return self.queryset.none()
        return super().get_queryset().filter(workspace_id=self.request.workspace.id)

    def _audit(self, verb, obj):
        if self.audit_name:
            from apps.audit.services import record
            record(self.request.workspace, self.request.user, f"{self.audit_name}.{verb}", obj)

    def perform_create(self, serializer):
        with transaction.atomic():
            obj = serializer.save(workspace=self.request.workspace)
            self._audit("created", obj)

    def perform_update(self, serializer):
        with transaction.atomic():
            self._audit("updated", serializer.save())

    def perform_destroy(self, instance):
        with transaction.atomic():
            self._audit("deleted", instance)
            instance.delete()


def page(view, queryset, serializer_class):
    """Paginate a queryset from a plain APIView."""
    paginator = Pagination()
    rows = paginator.paginate_queryset(queryset, view.request, view=view)
    return paginator.get_paginated_response(
        serializer_class(rows, many=True, context={"request": view.request}).data)
