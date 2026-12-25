"""MailboxService (FR-MBX-01..09, FR-DLV-04, FR-SND-08)."""
import base64
import copy
import hashlib
import logging
import os
import secrets
from datetime import timedelta
from urllib.parse import urlencode

import requests
from django.conf import settings
from django.core import signing
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from shared import cache, crypto
from shared.errors import Conflict, Forbidden, Invalid, NotFound, ProviderUnavailable, RuleFailed
from shared.windows import DEFAULT, validate_window

from . import dns as dnscheck
from . import transports
from .models import Mailbox, MailboxToken, SendingDomain

log = logging.getLogger("app")
MAX_DAILY_LIMIT = 2000
OAUTH = {
    "google": {
        "auth": "https://accounts.google.com/o/oauth2/v2/auth",
        "token": "https://oauth2.googleapis.com/token",
        "revoke": "https://oauth2.googleapis.com/revoke",
        "scopes": ["openid", "email", "https://www.googleapis.com/auth/gmail.send",
                   "https://www.googleapis.com/auth/gmail.readonly"],
        "extra": {"access_type": "offline", "prompt": "consent"},
    },
    "microsoft": {
        "auth": "https://login.microsoftonline.com/common/oauth2/v2.0/authorize",
        "token": "https://login.microsoftonline.com/common/oauth2/v2.0/token",
        "revoke": None,  # Microsoft has no token revocation endpoint; tokens are deleted locally
        "scopes": ["openid", "email", "offline_access", "https://graph.microsoft.com/Mail.Send",
                   "https://graph.microsoft.com/Mail.Read", "https://graph.microsoft.com/User.Read"],
        "extra": {},
    },
}


def queryset(ws):
    return Mailbox.objects.filter(workspace_id=ws.id).order_by("email")


def get(ws, mailbox_id):
    return Mailbox.objects.filter(workspace_id=ws.id, id=mailbox_id).first()


def require(ws, mailbox_id):
    mailbox = get(ws, mailbox_id)
    if mailbox is None:
        raise NotFound()
    return mailbox


def active_mailboxes(ws):
    return list(queryset(ws).filter(status="active"))


def warmup_cap(mailbox, now=None):
    """Today's cap: the warm-up ramp never exceeds the configured daily limit."""
    if not mailbox.warmup_enabled:
        return mailbox.daily_limit
    days = max(((now or timezone.now()) - mailbox.warmup_started_at).days, 0)
    return min(mailbox.daily_limit, mailbox.warmup_start + mailbox.warmup_step * days)


def effective_cap(mailbox, now=None):
    """Warm-up cap after the deliverability throttle (FR-DLV-05)."""
    cap = int(warmup_cap(mailbox, now) * float(mailbox.throttle_factor))
    return max(cap, 1) if warmup_cap(mailbox, now) else 0


def ramp_projection(mailbox, *, days=30, daily_limit=None, warmup_start=None, warmup_step=None, now=None):
    """Blueprint 18.2 ramp calculator. Nothing is saved; overrides answer "what if"."""
    now = now or timezone.now()
    plan = copy.copy(mailbox)  # a throwaway copy, never saved
    for field, value in (("daily_limit", daily_limit), ("warmup_start", warmup_start), ("warmup_step", warmup_step)):
        if value is not None:
            setattr(plan, field, value)
    if not plan.warmup_enabled and (warmup_start is not None or warmup_step is not None):
        plan.warmup_enabled, plan.warmup_started_at = True, now
    rows = []
    for offset in range(days):
        at = now + timedelta(days=offset)
        rows.append({"day": offset + 1, "date": at.date().isoformat(), "cap": effective_cap(plan, at)})
    full = None
    if not plan.warmup_enabled or plan.warmup_start >= plan.daily_limit:
        full = 1
    elif plan.warmup_step:
        needed = -(-(plan.daily_limit - plan.warmup_start) // plan.warmup_step)  # rounded up
        passed = max((now - plan.warmup_started_at).days, 0)
        full = max(needed - passed, 0) + 1
    return {"mailbox_id": str(mailbox.id), "email": mailbox.email, "warmup_enabled": plan.warmup_enabled,
            "daily_limit": plan.daily_limit, "warmup_start": plan.warmup_start, "warmup_step": plan.warmup_step,
            "throttle_factor": float(plan.throttle_factor), "full_volume_on_day": full,
            "total": sum(r["cap"] for r in rows), "days": rows}


def health_summary(ws):
    return [{"id": str(m.id), "email": m.email, "provider": m.provider, "status": m.status,
             "pause_reason": m.pause_reason, "health_score": float(m.health_score),
             "daily_limit": m.daily_limit, "todays_cap": effective_cap(m),
             "throttle_factor": float(m.throttle_factor)} for m in queryset(ws)]


def _check_new(ws, email):
    from apps.billing.services import limit
    if queryset(ws).filter(email=email).exclude(status="disconnected").exists():
        raise Conflict("That mailbox is already connected.")
    cap = limit(ws, "mailboxes")
    if cap and queryset(ws).exclude(status="disconnected").count() >= cap:
        raise RuleFailed("Your plan's mailbox limit is reached.", code="cap_reached")


def _audit(ws, actor, action, mailbox, request=None, **meta):
    from apps.audit.services import record
    record(ws, actor, action, mailbox, {"email": mailbox.email, **meta}, request)


def _upsert(ws, email, defaults):
    """Reconnecting a disconnected address reuses its row, so history stays attached."""
    mailbox = queryset(ws).filter(email=email).first()
    if mailbox is None:
        return Mailbox.objects.create(workspace_id=ws.id, email=email, sending_window=ws.default_send_window or DEFAULT,
                                      **defaults)
    for key, value in defaults.items():
        setattr(mailbox, key, value)
    mailbox.status, mailbox.pause_reason, mailbox.sync_cursor = "active", "", ""
    mailbox.save()
    return mailbox


@transaction.atomic
def connect_sandbox(ws, actor, *, email, sender_name="", request=None):
    email = email.strip().lower()
    _check_new(ws, email)
    mailbox = _upsert(ws, email, {"provider": "sandbox", "sender_name": sender_name, "smtp_config": {}})
    _audit(ws, actor, "mailbox.connected", mailbox, request, provider="sandbox")
    return mailbox


def verify_smtp(config, password):
    """Network check of the supplied credentials; skipped when live email is disabled."""
    if not settings.EMAIL_LIVE_SENDING:
        for host_key, port_key in (("host", "port"), ("imap_host", "imap_port")):
            if config.get(host_key):
                transports.resolve_host(config[host_key], config[port_key])
        return False
    try:
        transports.smtp_connect(config, password).quit()
        if config.get("imap_host"):
            transports.imap_connect(config, password).logout()
    except (Invalid, ProviderUnavailable):
        raise
    except Exception as exc:
        raise Invalid(f"The mail server rejected the connection ({type(exc).__name__}). Check host and password.")
    return True


def connect_smtp(ws, actor, *, email, password, host, port=587, username="", imap_host="", imap_port=993,
                 sender_name="", request=None):
    email = email.strip().lower()
    if port not in transports.SMTP_PORTS or (imap_host and imap_port not in transports.IMAP_PORTS):
        raise Invalid("Use SMTP port 25, 465, 587 or 2525 and IMAP port 993.")
    _check_new(ws, email)
    config = {"host": host.strip().lower(), "port": port, "username": username or email,
              "imap_host": imap_host.strip().lower(), "imap_port": imap_port}
    verified = verify_smtp(config, password)
    with transaction.atomic():
        mailbox = _upsert(ws, email, {"provider": "smtp", "sender_name": sender_name, "smtp_config": config})
        MailboxToken.objects.update_or_create(
            workspace_id=ws.id, mailbox=mailbox,
            defaults={"encrypted_password": crypto.encrypt(password, str(ws.id))})
        _audit(ws, actor, "mailbox.connected", mailbox, request, provider="smtp", verified=verified)
    return mailbox


def _client(provider):
    if provider not in OAUTH:
        raise Invalid("Unknown provider.")
    client_id = os.environ.get(f"{provider.upper()}_CLIENT_ID")
    secret = os.environ.get(f"{provider.upper()}_CLIENT_SECRET")
    if not client_id or not secret:
        raise RuleFailed(f"{provider.title()} sign-in is not configured on this server. "
                         "Connect with SMTP or a sandbox mailbox instead.", code="provider_not_configured")
    return client_id, secret


def redirect_uri():
    return os.environ.get("OAUTH_REDIRECT_URI") or f"{settings.PUBLIC_BASE_URL}/api/v1/oauth/callback"


def oauth_start(ws, user, provider):
    client_id, _ = _client(provider)
    cfg = OAUTH[provider]
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    state = signing.dumps({"w": str(ws.id), "u": str(user.id), "p": provider,
                           "v": base64.b64encode(crypto.encrypt(verifier, str(ws.id))).decode()}, salt="mbx-oauth")
    params = {"client_id": client_id, "redirect_uri": redirect_uri(), "response_type": "code",
              "scope": " ".join(cfg["scopes"]), "state": state, "code_challenge": challenge,
              "code_challenge_method": "S256", **cfg["extra"]}
    return f"{cfg['auth']}?{urlencode(params)}"


def read_state(state):
    try:
        data = signing.loads(state, salt="mbx-oauth", max_age=600)
    except signing.BadSignature:
        raise Invalid("This sign-in link is invalid or expired. Start again.")
    data["v"] = crypto.decrypt(base64.b64decode(data["v"]), data["w"])
    return data


def _token_request(provider, data):
    client_id, secret = _client(provider)
    try:
        res = requests.post(OAUTH[provider]["token"], data={**data, "client_id": client_id, "client_secret": secret},
                            timeout=15, allow_redirects=False)
    except requests.RequestException:
        raise ProviderUnavailable()
    if res.status_code != 200:
        raise ProviderUnavailable(f"{provider.title()} refused the authorisation ({res.status_code}).")
    return res.json()


def _account_email(provider, access_token):
    url = ("https://gmail.googleapis.com/gmail/v1/users/me/profile" if provider == "google"
           else "https://graph.microsoft.com/v1.0/me")
    res = requests.get(url, headers={"Authorization": f"Bearer {access_token}"}, timeout=15, allow_redirects=False)
    if res.status_code != 200:
        raise ProviderUnavailable("Could not read the mailbox address.")
    body = res.json()
    return (body.get("emailAddress") or body.get("mail") or body.get("userPrincipalName") or "").lower()


def _store_tokens(ws_id, mailbox, tokens):
    defaults = {"encrypted_access_token": crypto.encrypt(tokens["access_token"], str(ws_id)),
                "expires_at": timezone.now() + timedelta(seconds=int(tokens.get("expires_in", 3600)) - 60),
                "scopes": str(tokens.get("scope", "")).split()}
    if tokens.get("refresh_token"):
        defaults["encrypted_refresh_token"] = crypto.encrypt(tokens["refresh_token"], str(ws_id))
    MailboxToken.objects.update_or_create(workspace_id=ws_id, mailbox=mailbox, defaults=defaults)


def oauth_complete(ws, actor, data, code, request=None):
    """`data` comes from read_state; the caller has already authorised the user for `ws`."""
    provider = data["p"]
    tokens = _token_request(provider, {"grant_type": "authorization_code", "code": code,
                                       "redirect_uri": redirect_uri(), "code_verifier": data["v"]})
    email = _account_email(provider, tokens["access_token"])
    if not email:
        raise ProviderUnavailable("The provider did not return an email address.")
    with transaction.atomic():
        existing = queryset(ws).filter(email=email).first()
        if existing is None or existing.status == "disconnected":
            _check_new(ws, email)
        mailbox = _upsert(ws, email, {"provider": provider, "smtp_config": {}})
        _store_tokens(ws.id, mailbox, tokens)
        _audit(ws, actor, "mailbox.connected", mailbox, request, provider=provider)
    return mailbox


def secret_for(mailbox):
    """Decrypted credentials for a transport call. Refreshes an expired OAuth access token."""
    token = MailboxToken.objects.filter(mailbox=mailbox).first()
    if mailbox.provider == "sandbox":
        return {}
    if token is None:
        raise transports.NotSent("mailbox_has_no_credentials", retryable=True)
    ws_id = str(mailbox.workspace_id)
    if mailbox.provider == "smtp":
        return {"password": crypto.decrypt(token.encrypted_password, ws_id)}
    if token.expires_at and token.expires_at > timezone.now():
        return {"access_token": crypto.decrypt(token.encrypted_access_token, ws_id)}
    if not token.encrypted_refresh_token:
        raise transports.NotSent("oauth_reconnect_required", retryable=True)
    try:
        tokens = _token_request(mailbox.provider, {
            "grant_type": "refresh_token",
            "refresh_token": crypto.decrypt(token.encrypted_refresh_token, ws_id)})
    except (ProviderUnavailable, RuleFailed):
        raise transports.NotSent("oauth_refresh_failed", retryable=True)
    _store_tokens(ws_id, mailbox, tokens)
    return {"access_token": tokens["access_token"]}


@transaction.atomic
def disconnect(ws, mailbox, actor, request=None):
    """FR-MBX-07: revoke with the provider where possible and delete every stored secret."""
    token = MailboxToken.objects.filter(mailbox=mailbox).first()
    if token:
        url = OAUTH.get(mailbox.provider, {}).get("revoke")
        blob = token.encrypted_refresh_token or token.encrypted_access_token
        if url and blob:
            secret = crypto.decrypt(blob, str(ws.id))
            transaction.on_commit(lambda: _revoke(url, secret))
        token.delete()
    mailbox.status, mailbox.pause_reason, mailbox.smtp_config = "disconnected", "", {}
    mailbox.save(update_fields=["status", "pause_reason", "smtp_config"])
    _audit(ws, actor, "mailbox.disconnected", mailbox, request)


def _revoke(url, token):
    try:
        requests.post(url, data={"token": token}, timeout=10, allow_redirects=False)
    except requests.RequestException:
        log.warning("token revocation failed; the stored copy is already deleted")


@transaction.atomic
def update(ws, mailbox, actor, data, request=None):
    """Daily limit, warm-up and window settings (FR-MBX-06, FR-DLV-04)."""
    if "sending_window" in data:
        data["sending_window"] = validate_window(data["sending_window"])
    if data.get("daily_limit", 0) > MAX_DAILY_LIMIT and mailbox.provider != "sandbox":
        raise Invalid(f"The daily limit cannot exceed {MAX_DAILY_LIMIT} per mailbox.")
    if data.get("warmup_enabled") and not mailbox.warmup_enabled:
        data["warmup_started_at"] = timezone.now()
    for key, value in data.items():
        setattr(mailbox, key, value)
    mailbox.save()
    _audit(ws, actor, "mailbox.updated", mailbox, request, fields=sorted(data))
    return mailbox


@transaction.atomic
def pause(ws, mailbox, reason, actor=None, request=None):
    if mailbox.status != "active":
        return mailbox
    mailbox.status, mailbox.pause_reason = "paused", reason[:200]
    mailbox.save(update_fields=["status", "pause_reason"])
    _audit(ws, actor, "mailbox.paused", mailbox, request, reason=reason)
    cache.invalidate(ws.id, "deliverability")
    return mailbox


@transaction.atomic
def resume(ws, mailbox, actor, request=None):
    if mailbox.status == "disconnected":
        raise RuleFailed("Reconnect this mailbox first.")
    mailbox.status, mailbox.pause_reason, mailbox.throttle_factor = "active", "", 1
    mailbox.health_score, mailbox.health_reset_at = 100, timezone.now()
    mailbox.save(update_fields=["status", "pause_reason", "throttle_factor", "health_score", "health_reset_at"])
    _audit(ws, actor, "mailbox.resumed", mailbox, request)
    cache.invalidate(ws.id, "deliverability")
    return mailbox


def set_health(mailbox, score, throttle):
    mailbox.health_score, mailbox.throttle_factor = score, throttle
    mailbox.save(update_fields=["health_score", "throttle_factor"])


def mark_synced(mailbox_id, cursor):
    Mailbox.objects.filter(id=mailbox_id).update(sync_cursor=cursor[:200], last_synced_at=timezone.now())


def syncable(ws):
    return [m for m in queryset(ws).filter(status__in=("active", "paused")).exclude(provider="sandbox")
            if m.provider != "smtp" or m.smtp_config.get("imap_host")]


# Domains --------------------------------------------------------------------

def domains(ws):
    return SendingDomain.objects.filter(workspace_id=ws.id).order_by("domain")


def domain_provider(ws, domain):
    mailbox = queryset(ws).filter(email__iendswith=f"@{domain}").exclude(status="disconnected").first()
    return mailbox.provider if mailbox else "smtp"


def add_domain(ws, actor, domain, selector="", request=None):
    domain = domain.strip().lower().rstrip(".")
    if not dnscheck.DOMAIN_RE.match(domain):
        raise Invalid("Enter a domain such as example.com.")
    default = {"google": "google", "microsoft": "selector1"}.get(domain_provider(ws, domain), "default")
    row, created = SendingDomain.objects.get_or_create(workspace_id=ws.id, domain=domain,
                                                       defaults={"dkim_selector": selector or default})
    if not created and selector:
        row.dkim_selector = selector
        row.save(update_fields=["dkim_selector"])
    if created:
        from apps.audit.services import record
        record(ws, actor, "domain.added", row, {"domain": domain}, request)
    return row


def check_domain(ws, row, actor=None, request=None):
    from apps.audit.services import record
    statuses, records = dnscheck.check_domain(row.domain, row.dkim_selector, domain_provider(ws, row.domain))
    row.spf_status, row.dkim_status, row.dmarc_status = statuses["spf"], statuses["dkim"], statuses["dmarc"]
    row.records, row.last_checked_at = records, timezone.now()
    row.save()
    record(ws, actor, "domain.checked", row, statuses, request)
    return row


def domain_authenticated(ws, email):
    """True/False once the domain was checked, None when it never was."""
    row = domains(ws).filter(domain=email.rpartition("@")[2]).first()
    if row is None or row.last_checked_at is None:
        return None
    return "fail" not in (row.spf_status, row.dkim_status, row.dmarc_status)


def save_blocklist(row, result):
    row.blocklist, row.blocklist_checked_at = result, timezone.now()
    row.save(update_fields=["blocklist", "blocklist_checked_at"])
    return row


def domains_due_for_blocklist(ws, older_than, limit=5):
    return list(domains(ws).filter(Q(blocklist_checked_at=None) | Q(blocklist_checked_at__lt=older_than))[:limit])


def export_tables(ws):
    """This module's part of the workspace data export (no secrets)."""
    from shared.export import rows

    from . import models as m
    return {
        "mailboxes": rows(m.Mailbox, ws, "provider email sender_name daily_limit warmup_enabled warmup_start warmup_step warmup_started_at sending_window status pause_reason health_score"),
        "sending_domains": rows(m.SendingDomain, ws, "domain dkim_selector spf_status dkim_status dmarc_status records last_checked_at blocklist blocklist_checked_at"),
    }
