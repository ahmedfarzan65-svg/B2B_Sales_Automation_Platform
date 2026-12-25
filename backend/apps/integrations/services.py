"""API keys, signed webhooks and REST hooks (FR-INT-01, FR-INT-03..05)."""
import hashlib
import hmac
import json
import logging
import time
import uuid
from datetime import timedelta

from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone

from shared import permissions, safehttp
from shared.crypto import decrypt, encrypt, hash_token, new_token
from shared.errors import APIError, Forbidden, Invalid, NotFound, RuleFailed

from .models import APIKey, WebhookDelivery, WebhookEndpoint

log = logging.getLogger("worker")

EVENT_TYPES = ("lead.created", "email.replied", "deal.stage_changed")
# Keys can never approve AI actions, manage people, money, credentials or other keys' secrets.
NEVER_GRANTABLE = frozenset({
    "workspace.delete", "members.manage_owners", "members.manage", "billing.manage", "audit.export",
    "strategist.approve", "strategist.configure", "providers.manage", "mailboxes.manage", "workspace.export",
})
GRANTABLE = permissions.ALL - NEVER_GRANTABLE
RETRY_DELAYS = (60, 300, 1800, 7200, 43200)
MAX_ATTEMPTS = len(RETRY_DELAYS) + 1
MAX_KEYS = 20
MAX_ENDPOINTS = 20


def _audit(ws, actor, action, obj, metadata=None):
    from apps.audit.services import record
    record(ws, actor, action, obj, metadata)


# ---- API keys -------------------------------------------------------------------------------------
def _secret(ws):
    return f"pf_{ws.id.hex}_{new_token(32)}"


@transaction.atomic
def create_key(ws, actor, role, *, label, scopes, rate_limit_per_minute=60):
    """Returns (key, raw). The raw key is shown once; only its HMAC is stored."""
    scopes = sorted(set(scopes))
    if not scopes:
        raise Invalid("Choose at least one scope.")
    for scope in scopes:
        if scope not in GRANTABLE:
            raise Invalid(f"'{scope}' cannot be given to an API key.")
        if not permissions.has(role, scope):
            raise Forbidden(f"Your role does not include '{scope}'.")
    if APIKey.objects.filter(workspace_id=ws.id, revoked_at=None).count() >= MAX_KEYS:
        raise RuleFailed("This workspace already has the maximum number of active keys.")
    raw = _secret(ws)
    key = APIKey.objects.create(workspace_id=ws.id, label=label, scopes=scopes, created_by=actor,
                                rate_limit_per_minute=rate_limit_per_minute, key_hash=hash_token(raw),
                                prefix=f"{raw[:10]}...{raw[-4:]}"[:24])
    _audit(ws, actor, "apikey.created", key, {"scopes": scopes})
    return key, raw


def get_key(ws, key_id):
    key = APIKey.objects.filter(workspace_id=ws.id, id=key_id, revoked_at=None).first()
    if key is None:
        raise NotFound()
    return key


@transaction.atomic
def revoke_key(ws, key_id, actor):
    key = get_key(ws, key_id)
    key.revoked_at = timezone.now()
    key.save(update_fields=["revoked_at"])
    _audit(ws, actor, "apikey.revoked", key)


@transaction.atomic
def rotate_key(ws, key_id, actor, role):
    old = get_key(ws, key_id)
    revoke_key(ws, key_id, actor)
    return create_key(ws, actor, role, label=old.label, scopes=old.scopes,
                      rate_limit_per_minute=old.rate_limit_per_minute)


# ---- webhooks -------------------------------------------------------------------------------------
@transaction.atomic
def create_endpoint(ws, actor, *, url, event_types):
    safehttp.validate_url(url)  # SSRF: public http(s) address only
    events = sorted(set(event_types))
    if not events or set(events) - set(EVENT_TYPES):
        raise Invalid(f"Choose events from: {', '.join(EVENT_TYPES)}.")
    if WebhookEndpoint.objects.filter(workspace_id=ws.id).count() >= MAX_ENDPOINTS:
        raise RuleFailed("This workspace already has the maximum number of webhooks.")
    secret = "whsec_" + new_token(32)
    endpoint = WebhookEndpoint.objects.create(workspace_id=ws.id, url=url, event_types=events,
                                              secret_encrypted=encrypt(secret, str(ws.id)))
    _audit(ws, actor, "webhook.created", endpoint, {"events": events})
    return endpoint, secret


def get_endpoint(ws, endpoint_id):
    endpoint = WebhookEndpoint.objects.filter(workspace_id=ws.id, id=endpoint_id).first()
    if endpoint is None:
        raise NotFound()
    return endpoint


@transaction.atomic
def rotate_secret(ws, endpoint_id, actor):
    endpoint = get_endpoint(ws, endpoint_id)
    secret = "whsec_" + new_token(32)
    endpoint.secret_encrypted = encrypt(secret, str(ws.id))
    endpoint.save(update_fields=["secret_encrypted"])
    _audit(ws, actor, "webhook.secret_rotated", endpoint)
    return secret


def delete_endpoint(ws, endpoint_id, actor):
    endpoint = get_endpoint(ws, endpoint_id)
    _audit(ws, actor, "webhook.deleted", endpoint)
    endpoint.delete()


def sign(secret, timestamp, body: bytes):
    return "sha256=" + hmac.new(secret.encode(), f"{timestamp}.".encode() + body, hashlib.sha256).hexdigest()


def _post(endpoint, event_id, event_type, payload):
    """Returns (ok, http_status|None). Redirects are not followed, so they count as failures."""
    secret = decrypt(endpoint.secret_encrypted, str(endpoint.workspace_id))
    body = json.dumps({"id": str(event_id), "type": event_type, "workspace_id": str(endpoint.workspace_id),
                       "data": payload}, separators=(",", ":"), sort_keys=True).encode()
    timestamp = str(int(time.time()))
    headers = {"Content-Type": "application/json", "X-PF-Event": event_type, "X-PF-Event-Id": str(event_id),
               "X-PF-Timestamp": timestamp, "X-PF-Signature": sign(secret, timestamp, body)}
    try:
        status = safehttp.request("POST", endpoint.url, body=body, headers=headers, max_bytes=2000, timeout=8)[0]
    except APIError as exc:
        log.warning("webhook %s not delivered: %s", endpoint.id, exc.detail)
        return False, None
    return 200 <= status < 300, status


def queue_event(workspace_id, event_type, event_id, payload):
    """One delivery per (endpoint, event): replays of the outbox event are harmless."""
    made = 0
    for endpoint in WebhookEndpoint.objects.filter(workspace_id=workspace_id, active=True):
        if event_type in endpoint.event_types:
            made += WebhookDelivery.objects.get_or_create(
                endpoint=endpoint, event_id=event_id,
                defaults={"workspace_id": workspace_id, "event_type": event_type, "payload": payload})[1]
    return made


def deliver_due(workspace, limit=20):
    """At-least-once delivery with backoff; receivers de-duplicate on X-PF-Event-Id."""
    rows = list(WebhookDelivery.objects.select_for_update(skip_locked=True, of=("self",))
                .select_related("endpoint")
                .filter(workspace_id=workspace.id, status="pending", next_attempt_at__lte=timezone.now(),
                        endpoint__active=True).order_by("next_attempt_at")[:limit])
    for delivery in rows:
        ok, status = _post(delivery.endpoint, delivery.event_id, delivery.event_type, delivery.payload)
        delivery.attempts += 1
        delivery.response_status = status
        if ok:
            delivery.status = "delivered"
        elif delivery.attempts >= MAX_ATTEMPTS:
            delivery.status = "failed"
            delivery.next_attempt_at = timezone.now()
            from apps.platform_admin.services import alert
            alert(workspace.id, "webhook",
                  f"Webhook {delivery.event_type} failed after {delivery.attempts} attempts.")
        else:
            delivery.next_attempt_at = timezone.now() + timedelta(seconds=RETRY_DELAYS[delivery.attempts - 1])
        delivery.save(update_fields=["attempts", "response_status", "status", "next_attempt_at"])
    return len(rows)


def test_endpoint(ws, endpoint_id):
    endpoint = get_endpoint(ws, endpoint_id)
    ok, status = _post(endpoint, uuid.uuid4(), "ping", {"message": "Test delivery from ProspectFlow"})
    return {"delivered": ok, "response_status": status}


def delivery_counts(workspace_id):
    return WebhookDelivery.objects.filter(workspace_id=workspace_id).aggregate(
        pending=Count("id", filter=Q(status="pending")), failed=Count("id", filter=Q(status="failed")))


def failed_deliveries(workspace_id, limit=200):
    return [{"id": str(d.id), "kind": "webhook", "name": d.event_type, "attempts": d.attempts,
             "error": f"HTTP {d.response_status}" if d.response_status else "Endpoint unreachable",
             "failed_at": d.next_attempt_at}
            for d in WebhookDelivery.objects.filter(workspace_id=workspace_id, status="failed")[:limit]]


def requeue_delivery(workspace_id, delivery_id):
    return WebhookDelivery.objects.filter(workspace_id=workspace_id, id=delivery_id, status="failed").update(
        status="pending", attempts=0, next_attempt_at=timezone.now())


def sample_payload(event_type):
    samples = {
        "lead.created": {"lead_id": "00000000-0000-0000-0000-000000000001", "email": "sample@example.com",
                         "first_name": "Sam", "last_name": "Sample", "company_name": "Example Co"},
        "email.replied": {"thread_id": "00000000-0000-0000-0000-000000000002",
                          "contact_id": "00000000-0000-0000-0000-000000000003", "label": "interested",
                          "confidence": 0.92},
        "deal.stage_changed": {"deal_id": "00000000-0000-0000-0000-000000000004",
                               "from": "00000000-0000-0000-0000-000000000005",
                               "to": "00000000-0000-0000-0000-000000000006"},
    }
    if event_type not in samples:
        raise NotFound("Unknown event.")
    return [{"id": "00000000-0000-0000-0000-000000000000", "type": event_type, "data": samples[event_type]}]


def export_tables(ws):
    """This module's part of the workspace data export (no secrets)."""
    from shared.export import rows

    from . import models as m
    return {
        "api_keys": rows(m.APIKey, ws, "label prefix scopes created_by last_used_at revoked_at"),
        "webhook_endpoints": rows(m.WebhookEndpoint, ws, "event_types active"),
    }
