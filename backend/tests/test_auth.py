import pytest
from rest_framework.test import APIClient

from conftest import PASSWORD

pytestmark = pytest.mark.django_db


def post(client, path, data):
    return client.post(f"/api/v1/{path}", data, format="json")


def register_and_verify(client, email="new@example.test"):
    from django.core import mail
    r = post(client, "auth/register", {"email": email, "password": PASSWORD, "full_name": "New Buyer"})
    assert r.status_code == 201, r.content
    token = mail.outbox[-1].body.split("token=")[1].strip()
    assert post(client, "auth/verify-email", {"token": token}).status_code == 200
    return token


def test_register_verify_login_create_workspace():
    c = APIClient()
    token = register_and_verify(c)
    assert post(c, "auth/verify-email", {"token": token}).status_code == 400  # single use
    r = post(c, "auth/login", {"email": "NEW@example.test", "password": PASSWORD})
    assert r.status_code == 200, r.content
    assert r.json()["data"]["workspaces"] == []  # nothing is auto-created
    r = post(c, "workspaces", {"name": "Northbridge Cloud"})
    assert r.status_code == 201, r.content
    assert r.json()["data"]["current_user_role"] == "owner"


def test_unverified_cannot_sign_in():
    c = APIClient()
    post(c, "auth/register", {"email": "u@example.test", "password": PASSWORD, "full_name": "U"})
    r = post(c, "auth/login", {"email": "u@example.test", "password": PASSWORD})
    assert r.status_code == 401 and r.json()["error"]["code"] == "email_unverified"


def test_lockout_after_repeated_failures():
    c = APIClient()
    register_and_verify(c)
    for _ in range(5):
        assert post(c, "auth/login", {"email": "new@example.test", "password": "wrong"}).status_code == 401
    r = post(c, "auth/login", {"email": "new@example.test", "password": PASSWORD})
    assert r.status_code == 429 and "Retry-After" in r.headers


def test_registration_does_not_reveal_existing_accounts():
    c = APIClient()
    register_and_verify(c)
    r = post(c, "auth/register", {"email": "new@example.test", "password": PASSWORD, "full_name": "X"})
    assert r.status_code == 201


def test_weak_password_rejected():
    r = post(APIClient(), "auth/register", {"email": "w@example.test", "password": "password1", "full_name": "W"})
    assert r.status_code == 400 and "password" in r.json()["error"]["fields"]


def test_password_reset_revokes_sessions():
    from django.core import mail
    c = APIClient()
    register_and_verify(c)
    post(c, "auth/login", {"email": "new@example.test", "password": PASSWORD})
    post(APIClient(), "auth/password-reset", {"email": "new@example.test"})
    token = mail.outbox[-1].body.split("token=")[1].strip()
    r = post(APIClient(), "auth/password-reset/confirm", {"token": token, "password": "An0ther-Passphrase!"})
    assert r.status_code == 200, r.content
    assert c.get("/api/v1/auth/me").status_code == 401


def test_csrf_enforced_for_anonymous_and_session():
    c = APIClient(enforce_csrf_checks=True)
    assert post(c, "auth/login", {"email": "a@b.co", "password": "x"}).status_code == 403


def test_workspace_idle_timeout_expires_the_session(owner):
    """FR-WS-12: the workspace's own inactivity limit signs an idle user out."""
    import time

    client = APIClient()
    client.login(username=owner.user.email, password=PASSWORD)
    ws = owner.workspace
    ws.session_idle_minutes = 10
    ws.save(update_fields=["session_idle_minutes"])

    def idle(minutes):
        session = client.session
        session["last_seen"] = int(time.time()) - minutes * 60
        session.save()
        return client.get("/api/v1/auth/me").status_code

    client.get("/api/v1/auth/me")
    assert idle(8) == 200
    assert idle(12) in (401, 403)


def test_two_factor_is_optional_then_required_at_sign_in():
    """FR-WS-10."""
    import pyotp

    c = APIClient()
    register_and_verify(c)
    login = {"email": "new@example.test", "password": PASSWORD}
    assert post(c, "auth/login", login).status_code == 200
    secret = post(c, "auth/totp/setup", {}).json()["data"]["secret"]
    assert post(c, "auth/totp/enable", {"code": pyotp.TOTP(secret).now()}).status_code == 200
    other = APIClient()
    assert post(other, "auth/login", login).status_code == 401
    assert post(other, "auth/login", {**login, "otp": pyotp.TOTP(secret).now()}).status_code == 200
