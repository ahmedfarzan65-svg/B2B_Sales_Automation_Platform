"""RegistrationService, SessionService (FR-WS-01/02/09/10)."""
from datetime import timedelta

import pyotp
from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.contrib.sessions.models import Session
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from shared import crypto
from shared.mail import send_system
from shared.errors import AuthRequired, Invalid, RateLimited

from .models import OneTimeToken, User

MAX_FAILURES, LOCK_FOR = 5, timedelta(minutes=15)
TTL = {"verify": timedelta(hours=24), "reset": timedelta(minutes=30)}


def check_password_policy(password, user=None):
    try:
        validate_password(password, user)
    except ValidationError as exc:
        raise Invalid("Choose a stronger password.", fields={"password": exc.messages})


def _send_link(user, purpose):
    token = crypto.new_token()
    OneTimeToken.objects.filter(user=user, purpose=purpose, used_at=None).update(used_at=timezone.now())
    OneTimeToken.objects.create(user=user, purpose=purpose, token_hash=crypto.hash_token(token),
                                expires_at=timezone.now() + TTL[purpose])
    path, subject = (("verify-email", "Verify your email") if purpose == "verify"
                     else ("reset-password", "Reset your password"))
    send_system(f"{subject} · ProspectFlow", f"{subject}: {settings.PUBLIC_BASE_URL}/{path}?token={token}",
                user.email)
    return token


def register(email, password, full_name):
    """Responds identically for existing addresses so accounts cannot be enumerated."""
    email = email.strip().lower()
    check_password_policy(password, User(email=email, full_name=full_name))
    existing = User.objects.filter(email=email).first()
    if existing is None:
        try:
            with transaction.atomic():
                user = User.objects.create_user(email, password, full_name=full_name.strip())
        except IntegrityError:
            return None
        return _send_link(user, "verify")
    if not existing.email_verified_at:
        return _send_link(existing, "verify")
    send_system("You already have an account", f"Sign in at {settings.PUBLIC_BASE_URL}/login", email)
    return None


def _consume(token, purpose):
    row = (OneTimeToken.objects.select_for_update().select_related("user")
           .filter(token_hash=crypto.hash_token(token), purpose=purpose, used_at=None,
                   expires_at__gt=timezone.now()).first())
    if row is None:
        raise Invalid("This link is invalid or has expired.", code="invalid_token")
    row.used_at = timezone.now()
    row.save(update_fields=["used_at"])
    return row.user


@transaction.atomic
def verify_email(token):
    user = _consume(token, "verify")
    user.email_verified_at = user.email_verified_at or timezone.now()
    user.save(update_fields=["email_verified_at"])
    return user


def resend_verification(email):
    user = User.objects.filter(email=email.strip().lower(), email_verified_at=None).first()
    return _send_link(user, "verify") if user else None


def request_reset(email):
    user = User.objects.filter(email=email.strip().lower(), is_active=True).first()
    return _send_link(user, "reset") if user else None


@transaction.atomic
def reset_password(token, password):
    user = _consume(token, "reset")
    check_password_policy(password, user)
    user.set_password(password)
    user.failed_logins, user.locked_until = 0, None
    user.save(update_fields=["password", "failed_logins", "locked_until"])
    revoke_sessions(user)
    return user


def revoke_sessions(user, keep_key=None):
    for session in Session.objects.filter(expire_date__gt=timezone.now()).iterator():
        if session.session_key != keep_key and session.get_decoded().get("_auth_user_id") == str(user.pk):
            session.delete()


def _fail(user):
    user.failed_logins += 1
    if user.failed_logins >= MAX_FAILURES:
        user.locked_until, user.failed_logins = timezone.now() + LOCK_FOR, 0
    user.save(update_fields=["failed_logins", "locked_until"])


def check_credentials(email, password, otp=""):
    """Returns (user, error). Errors are returned, not raised, so lockout counters commit."""
    user = User.objects.select_for_update().filter(email=email.strip().lower(), is_active=True).first()
    bad = AuthRequired("Email or password is incorrect.", code="invalid_credentials")
    if user is None:
        User().set_password(password)  # equalise timing
        return None, bad
    if user.locked_until and user.locked_until > timezone.now():
        wait = int((user.locked_until - timezone.now()).total_seconds())
        return None, RateLimited("Too many failed attempts. Try again in a few minutes.", retry_after=wait)
    if not user.check_password(password):
        _fail(user)
        return None, bad
    if not user.email_verified_at:
        return None, AuthRequired("Verify your email before signing in.", code="email_unverified")
    if user.totp_enabled:
        if not otp:
            return None, AuthRequired("Enter the code from your authenticator app.", code="otp_required")
        if not pyotp.TOTP(totp_secret(user)).verify(otp, valid_window=1):
            _fail(user)
            return None, AuthRequired("That code is not valid.", code="otp_required")
    if user.failed_logins or user.locked_until:
        user.failed_logins, user.locked_until = 0, None
        user.save(update_fields=["failed_logins", "locked_until"])
    return user, None


def totp_secret(user):
    return crypto.decrypt(user.totp_secret, str(user.id))


def begin_totp(user):
    if user.totp_enabled:
        raise Invalid("Two-factor authentication is already on.")
    secret = pyotp.random_base32()
    user.totp_secret = crypto.encrypt(secret, str(user.id))
    user.save(update_fields=["totp_secret"])
    return secret, pyotp.TOTP(secret).provisioning_uri(user.email, issuer_name="ProspectFlow")


def set_totp(user, code, enabled):
    if not user.totp_secret or not pyotp.TOTP(totp_secret(user)).verify(code, valid_window=1):
        raise Invalid("That code is not valid.")
    user.totp_enabled = enabled
    if not enabled:
        user.totp_secret = None
    user.save(update_fields=["totp_enabled", "totp_secret"])
