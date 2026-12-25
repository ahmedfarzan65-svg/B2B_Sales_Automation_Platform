from django.conf import settings
from django.contrib.auth import login, logout, update_session_auth_hash
from django.middleware.csrf import get_token
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.services import record
from shared.errors import Invalid
from shared.ratelimit import client_ip, hit

from . import services


def user_payload(user):
    from apps.platform_admin.services import is_staff
    from apps.tenancy.services import workspaces_for
    return {
        "id": str(user.id), "email": user.email, "full_name": user.full_name,
        "email_verified": bool(user.email_verified_at), "totp_enabled": user.totp_enabled,
        "is_platform_staff": is_staff(user),
        "workspaces": [{"id": str(m.workspace_id), "name": m.workspace.name, "role": m.role,
                        "type": m.workspace.workspace_type, "status": m.workspace.status}
                       for m in workspaces_for(user)],
    }


class RegisterIn(serializers.Serializer):
    email = serializers.EmailField(max_length=254)
    password = serializers.CharField(max_length=128, trim_whitespace=False)
    full_name = serializers.CharField(max_length=120)


class LoginIn(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(max_length=128, trim_whitespace=False)
    otp = serializers.CharField(max_length=8, required=False, allow_blank=True)


class EmailIn(serializers.Serializer):
    email = serializers.EmailField()


class TokenIn(serializers.Serializer):
    token = serializers.CharField(max_length=200)


class ResetIn(TokenIn):
    password = serializers.CharField(max_length=128, trim_whitespace=False)


class OtpIn(serializers.Serializer):
    code = serializers.CharField(max_length=8)


class PasswordChangeIn(serializers.Serializer):
    current_password = serializers.CharField(max_length=128, trim_whitespace=False)
    new_password = serializers.CharField(max_length=128, trim_whitespace=False)


def valid(cls, request):
    s = cls(data=request.data)
    s.is_valid(raise_exception=True)
    return s.validated_data


class Public(APIView):
    """Anonymous endpoints: CSRF enforced explicitly, rate limited per client."""
    permission_classes = [AllowAny]
    limit, window = 10, 60

    @method_decorator(csrf_protect)
    def dispatch(self, *args, **kwargs):
        return super().dispatch(*args, **kwargs)

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        hit(type(self).__name__, client_ip(request), self.limit, self.window)


def _debug_token(body, token):
    # Local development only, so the flow can be completed without a mail server.
    if settings.DEBUG and token and not settings.SMTP_HOST:
        body["dev_token"] = token
    return body


class CsrfView(APIView):
    permission_classes = [AllowAny]

    @method_decorator(ensure_csrf_cookie)
    def get(self, request):
        return Response({"csrf_token": get_token(request)})


class Register(Public):
    @extend_schema(request=RegisterIn)
    def post(self, request):
        data = valid(RegisterIn, request)
        token = services.register(**data)
        return Response(_debug_token({"verification_required": True}, token), status=201)


class VerifyEmail(Public):
    @extend_schema(request=TokenIn)
    def post(self, request):
        services.verify_email(valid(TokenIn, request)["token"])
        return Response({"verified": True})


class ResendVerification(Public):
    limit = 3

    @extend_schema(request=EmailIn)
    def post(self, request):
        token = services.resend_verification(valid(EmailIn, request)["email"])
        return Response(_debug_token({"sent": True}, token))


class Login(Public):
    @extend_schema(request=LoginIn)
    def post(self, request):
        data = valid(LoginIn, request)
        user, error = services.check_credentials(data["email"], data["password"], data.get("otp", ""))
        if error:
            headers = {"Retry-After": str(error.wait)} if getattr(error, "wait", None) else {}
            return Response({"code": error.code, "message": str(error.detail)},
                            status=error.status_code, headers=headers)
        login(request._request, user)
        return Response(user_payload(user))


class Logout(APIView):
    def post(self, request):
        logout(request._request)
        return Response(status=204)


class Me(APIView):
    def get(self, request):
        return Response(user_payload(request.user))


class PasswordResetRequest(Public):
    limit = 5

    @extend_schema(request=EmailIn)
    def post(self, request):
        token = services.request_reset(valid(EmailIn, request)["email"])
        return Response(_debug_token({"sent": True}, token))


class PasswordResetConfirm(Public):
    @extend_schema(request=ResetIn)
    def post(self, request):
        data = valid(ResetIn, request)
        user = services.reset_password(data["token"], data["password"])
        record(None, user, "account.password_reset", user, request=request)
        return Response({"reset": True})


class PasswordChange(APIView):
    @extend_schema(request=PasswordChangeIn)
    def post(self, request):
        data = valid(PasswordChangeIn, request)
        hit("pwchange", str(request.user.id), 5, 300)
        if not request.user.check_password(data["current_password"]):
            raise Invalid("Your current password is incorrect.")
        services.check_password_policy(data["new_password"], request.user)
        request.user.set_password(data["new_password"])
        request.user.save(update_fields=["password"])
        update_session_auth_hash(request._request, request.user)
        services.revoke_sessions(request.user, keep_key=request._request.session.session_key)
        record(None, request.user, "account.password_changed", request.user, request=request)
        return Response({"changed": True})


class TotpSetup(APIView):
    def post(self, request):
        secret, uri = services.begin_totp(request.user)
        return Response({"secret": secret, "otpauth_uri": uri})


class TotpEnable(APIView):
    @extend_schema(request=OtpIn)
    def post(self, request):
        hit("totp", str(request.user.id), 10, 300)
        services.set_totp(request.user, valid(OtpIn, request)["code"], True)
        record(None, request.user, "account.totp_enabled", request.user, request=request)
        return Response({"totp_enabled": True})


class TotpDisable(APIView):
    @extend_schema(request=OtpIn)
    def post(self, request):
        hit("totp", str(request.user.id), 10, 300)
        services.set_totp(request.user, valid(OtpIn, request)["code"], False)
        record(None, request.user, "account.totp_disabled", request.user, request=request)
        return Response({"totp_enabled": False})
