"""Stable API error codes (blueprint E.8). Raise these from services; the API renders them."""
from rest_framework import exceptions


class APIError(exceptions.APIException):
    status_code = 400
    code = "validation_error"
    default_detail = "The request is not valid."

    def __init__(self, message=None, code=None, fields=None):
        self.code = code or self.code
        self.fields = fields
        super().__init__(message or self.default_detail)


class Invalid(APIError):
    pass


class AuthRequired(APIError):
    status_code, code, default_detail = 401, "authentication_required", "Sign in to continue."


class Forbidden(APIError):
    status_code, code, default_detail = 403, "permission_denied", "You cannot perform this action."


class NotFound(APIError):
    status_code, code, default_detail = 404, "resource_not_found", "That record was not found."


class Conflict(APIError):
    status_code, code, default_detail = 409, "conflict", "The record changed or already exists."


class RuleFailed(APIError):
    status_code, code, default_detail = 422, "business_rule_failed", "A business rule prevents this."


class RateLimited(APIError):
    status_code, code, default_detail = 429, "rate_limited", "Too many requests. Try again shortly."

    def __init__(self, message=None, retry_after=60):
        super().__init__(message)
        self.wait = retry_after


class ProviderUnavailable(APIError):
    status_code, code, default_detail = 502, "provider_unavailable", "The external provider is unavailable."
