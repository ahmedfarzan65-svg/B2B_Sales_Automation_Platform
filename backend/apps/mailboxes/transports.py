"""Mail transports (FR-MBX-01/02/05, NFR-PRIV-03).

`send` outcomes are explicit so the sender can never duplicate an email:
  * returns a provider id            -> accepted
  * raises NotSent                   -> definitely not accepted (safe to retry when `retryable`)
  * raises anything else             -> unknown; the caller must treat the message as possibly sent
Sandbox is used for sandbox mailboxes and whenever live email is not explicitly allowed.
"""
import base64
import imaplib
import logging
import smtplib
import socket
import uuid
from collections import deque
from datetime import timedelta

import requests
from django.conf import settings
from django.utils import timezone

from shared.safehttp import _public_ip

log = logging.getLogger("worker")
SMTP_PORTS = (25, 465, 587, 2525)
IMAP_PORTS = (993,)
TIMEOUT = 30
SANDBOX_OUTBOX = deque(maxlen=500)  # inspectable record of sandbox deliveries (dev and tests)


class NotSent(Exception):
    def __init__(self, code, retryable=False, bounce=False):
        super().__init__(code)
        self.code, self.retryable, self.bounce = code[:200], retryable, bounce


def is_live(recipient):
    if not settings.EMAIL_LIVE_SENDING:
        return False
    return recipient.lower() in settings.EMAIL_ALLOWLIST  # NFR-PRIV-03: an empty list means nobody


def resolve_host(host, port):
    """SSRF guard: a user supplied mail server must be a public address (loopback allowed in DEBUG)."""
    if settings.DEBUG and host in ("localhost", "127.0.0.1"):
        return "127.0.0.1"
    return _public_ip(host, port)


class _PinnedSMTP(smtplib.SMTP):
    def _get_socket(self, host, port, timeout):
        return socket.create_connection((resolve_host(host, port), port), timeout)


class _PinnedSMTPSSL(smtplib.SMTP_SSL):
    def _get_socket(self, host, port, timeout):
        sock = socket.create_connection((resolve_host(host, port), port), timeout)
        return self.context.wrap_socket(sock, server_hostname=self._host)


class _PinnedIMAP(imaplib.IMAP4_SSL):
    def _create_socket(self, timeout):
        sock = socket.create_connection((resolve_host(self.host, self.port), self.port), timeout)
        return self.ssl_context.wrap_socket(sock, server_hostname=self.host)


def smtp_connect(config, password):
    import ssl
    host, port = config["host"], int(config.get("port", 587))
    context = ssl.create_default_context()
    if port == 465:
        client = _PinnedSMTPSSL(host, port, timeout=TIMEOUT, context=context)
    else:
        client = _PinnedSMTP(host, port, timeout=TIMEOUT)
        client.starttls(context=context)  # raises if the server cannot do TLS: never send in clear text
    client.login(config["username"], password)
    return client


def imap_connect(config, password):
    import ssl
    client = _PinnedIMAP(config["imap_host"], int(config.get("imap_port", 993)),
                         ssl_context=ssl.create_default_context(), timeout=TIMEOUT)
    client.login(config["username"], password)
    return client


class SandboxTransport:
    name = "sandbox"

    def send(self, mailbox, secret, message, recipient):
        provider_id = f"sandbox-{uuid.uuid4().hex}"
        SANDBOX_OUTBOX.append({"id": provider_id, "to": recipient, "from": mailbox.email, "message": message})
        return provider_id

    def fetch(self, mailbox, secret, cursor):
        return [], cursor


class SMTPTransport:
    name = "smtp"

    def send(self, mailbox, secret, message, recipient):
        try:
            client = smtp_connect(mailbox.smtp_config, secret["password"])
        except smtplib.SMTPAuthenticationError:
            raise NotSent("smtp_auth_failed", retryable=True)
        except Exception as exc:  # nothing was transmitted yet
            raise NotSent(f"smtp_connect_{type(exc).__name__}", retryable=True)
        try:
            client.sendmail(mailbox.email, [recipient], message.as_bytes())
        except smtplib.SMTPRecipientsRefused as exc:
            code = next(iter(exc.recipients.values()))[0]
            raise NotSent(f"smtp_recipient_{code}", retryable=code < 500, bounce=code >= 500)
        except smtplib.SMTPResponseException as exc:  # explicit refusal by the server
            raise NotSent(f"smtp_{exc.smtp_code}", retryable=exc.smtp_code < 500)
        finally:
            try:
                client.quit()
            except Exception:
                pass
        return message["Message-ID"]

    def fetch(self, mailbox, secret, cursor):
        """Returns ([raw RFC822 bytes], new_cursor). Cursor is the last seen IMAP UID."""
        client = imap_connect(mailbox.smtp_config, secret["password"])
        try:
            client.select("INBOX", readonly=True)
            if cursor:
                _, data = client.uid("search", None, f"UID {int(cursor) + 1}:*")
            else:
                since = (timezone.now() - timedelta(days=7)).strftime("%d-%b-%Y")
                _, data = client.uid("search", None, f"SINCE {since}")
            uids = [int(u) for u in data[0].split() if int(u) > int(cursor or 0)][:100]
            messages = []
            for uid in uids:
                _, parts = client.uid("fetch", str(uid), "(BODY.PEEK[])")
                if parts and isinstance(parts[0], tuple):
                    messages.append(parts[0][1])
            return messages, str(uids[-1]) if uids else cursor
        finally:
            try:
                client.logout()
            except Exception:
                pass


def _api(method, url, token, **kw):
    headers = {"Authorization": f"Bearer {token}", **kw.pop("headers", {})}
    return requests.request(method, url, headers=headers, timeout=TIMEOUT, allow_redirects=False, **kw)


def _api_send(url, secret, **kw):
    try:
        res = _api("POST", url, secret["access_token"], **kw)
    except requests.ConnectTimeout:
        raise NotSent("provider_connect_timeout", retryable=True)
    if res.status_code < 300:
        return res
    if res.status_code < 500:
        raise NotSent(f"provider_{res.status_code}", retryable=res.status_code in (401, 429))
    raise RuntimeError(f"provider_{res.status_code}")  # outcome unknown


class GmailTransport:
    name = "google"
    BASE = "https://gmail.googleapis.com/gmail/v1/users/me/messages"

    def send(self, mailbox, secret, message, recipient):
        res = _api_send(f"{self.BASE}/send", secret,
                        json={"raw": base64.urlsafe_b64encode(message.as_bytes()).decode()})
        return res.json().get("id", message["Message-ID"])

    def fetch(self, mailbox, secret, cursor):
        started = int(timezone.now().timestamp())
        after = int(cursor or started - 7 * 86400)
        res = _api("GET", self.BASE, secret["access_token"], params={"q": f"in:inbox after:{after}", "maxResults": 100})
        res.raise_for_status()
        messages = []
        for item in res.json().get("messages", []):
            one = _api("GET", f"{self.BASE}/{item['id']}", secret["access_token"], params={"format": "raw"})
            one.raise_for_status()
            messages.append(base64.urlsafe_b64decode(one.json()["raw"] + "=="))
        return messages, str(started - 60)  # overlap is harmless: ingestion dedupes on Message-ID


class GraphTransport:
    name = "microsoft"
    BASE = "https://graph.microsoft.com/v1.0/me"

    def send(self, mailbox, secret, message, recipient):
        _api_send(f"{self.BASE}/sendMail", secret, data=base64.b64encode(message.as_bytes()),
                  headers={"Content-Type": "text/plain"})
        return message["Message-ID"]

    def fetch(self, mailbox, secret, cursor):
        started = timezone.now()
        since = cursor or (started - timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%SZ")
        res = _api("GET", f"{self.BASE}/mailFolders/inbox/messages", secret["access_token"],
                   params={"$filter": f"receivedDateTime ge {since}", "$select": "id", "$top": 100,
                           "$orderby": "receivedDateTime"})
        res.raise_for_status()
        messages = []
        for item in res.json().get("value", []):
            one = _api("GET", f"{self.BASE}/messages/{item['id']}/$value", secret["access_token"])
            one.raise_for_status()
            messages.append(one.content)
        return messages, (started - timedelta(minutes=1)).strftime("%Y-%m-%dT%H:%M:%SZ")


_REAL = {"smtp": SMTPTransport(), "google": GmailTransport(), "microsoft": GraphTransport()}
_SANDBOX = SandboxTransport()


def transport_for(mailbox, recipient):
    if mailbox.provider in _REAL and is_live(recipient):
        return _REAL[mailbox.provider]
    return _SANDBOX


def reader_for(mailbox):
    return _REAL.get(mailbox.provider, _SANDBOX)
