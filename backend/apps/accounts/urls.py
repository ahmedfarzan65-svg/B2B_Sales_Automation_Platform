from django.urls import path

from . import views as v

urlpatterns = [
    path("auth/csrf", v.CsrfView.as_view()),
    path("auth/register", v.Register.as_view()),
    path("auth/verify-email", v.VerifyEmail.as_view()),
    path("auth/resend-verification", v.ResendVerification.as_view()),
    path("auth/login", v.Login.as_view()),
    path("auth/logout", v.Logout.as_view()),
    path("auth/me", v.Me.as_view()),
    path("auth/password-reset", v.PasswordResetRequest.as_view()),
    path("auth/password-reset/confirm", v.PasswordResetConfirm.as_view()),
    path("auth/password-change", v.PasswordChange.as_view()),
    path("auth/totp/setup", v.TotpSetup.as_view()),
    path("auth/totp/enable", v.TotpEnable.as_view()),
    path("auth/totp/disable", v.TotpDisable.as_view()),
]
