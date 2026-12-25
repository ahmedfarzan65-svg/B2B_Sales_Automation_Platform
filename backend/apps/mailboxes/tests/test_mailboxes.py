"""FR-MBX-01..09."""
from urllib.parse import parse_qs, urlparse

import dns.resolver
import pytest
from django.utils import timezone

from apps.mailboxes import dns as dnscheck, services, transports
from apps.mailboxes.models import Mailbox, MailboxToken
from apps.sending.tests import factory

pytestmark = pytest.mark.django_db

ZONE = {
    "good.test": ["v=spf1 include:_spf.google.com ~all"], "google._domainkey.good.test": ["v=DKIM1; k=rsa; p=ABC"],
    "_dmarc.good.test": ["v=DMARC1; p=reject"], "bad.test": ["v=spf1 +all"],
}


@pytest.fixture
def fake_dns(monkeypatch):
    monkeypatch.setattr(dnscheck, "txt", lambda name: ZONE.get(name, []))


def test_spf_dkim_dmarc_with_tree_walk(fake_dns):
    statuses, records = dnscheck.check_domain("good.test", "google", "google")
    assert statuses == {"spf": "pass", "dkim": "pass", "dmarc": "pass"}
    assert dnscheck.check_dmarc("mail.good.test")[0] == "pass"  # inherited from the parent
    statuses, records = dnscheck.check_domain("bad.test", "default", "smtp")
    assert statuses == {"spf": "fail", "dkim": "fail", "dmarc": "fail"}
    assert records["dmarc"]["recommended"].startswith("v=DMARC1") and records["dkim"]["host"].startswith("default.")


def test_dns_outage_is_unknown_not_fail(monkeypatch):
    def boom(*a, **k):
        raise dns.resolver.NoNameservers()
    monkeypatch.setattr(dns.resolver, "resolve", boom)
    assert set(dnscheck.check_domain("x.test", "default", "smtp")[0].values()) == {"unknown"}


def test_domain_wizard_api(owner, outsider, fake_dns):
    row = owner.post("domains", {"domain": "Good.Test", "dkim_selector": "google"})
    assert row.status_code == 201
    did = row.json()["data"]["id"]
    owner.post("mailboxes/sandbox", {"email": "a@good.test"})
    checked = owner.post(f"domains/{did}/check").json()["data"]
    assert checked["dmarc_status"] == "pass" and checked["records"]["spf"]["recommended"]
    assert owner.get(f"domains/{did}/health").json()["data"]["dkim_status"] == "pass"
    assert owner.post("domains", {"domain": "not a domain"}).status_code == 400
    assert outsider.post(f"domains/{did}/check").status_code == 404


def test_connect_update_pause_disconnect(owner, outsider, member, settings):
    settings.DEBUG = True
    made = owner.post("mailboxes/smtp", {"email": "s@acme.test", "password": "pw-secret-123", "host": "localhost",
                                         "imap_host": "localhost"})
    assert made.status_code == 201, made.json()
    mid = made.json()["data"]["id"]
    assert "pw-secret-123" not in str(made.json())
    with owner.ctx():
        token = MailboxToken.objects.get()
        assert b"pw-secret-123" not in bytes(token.encrypted_password)
        assert services.secret_for(Mailbox.objects.get(id=mid)) == {"password": "pw-secret-123"}
    upd = owner.patch(f"mailboxes/{mid}", {"daily_limit": 80, "sending_window":
                                           {"days": [0], "start": "08:00", "end": "10:00"}})
    assert upd.json()["data"]["daily_limit"] == 80 and upd.json()["data"]["todays_cap"] == 10
    assert owner.patch(f"mailboxes/{mid}", {"sending_window": {"days": [9]}}).status_code == 400
    assert owner.post(f"mailboxes/{mid}/pause").json()["data"]["status"] == "paused"
    assert outsider.get(f"mailboxes/{mid}").status_code == 404
    assert outsider.delete(f"mailboxes/{mid}").status_code == 404
    assert member.delete(f"mailboxes/{mid}").status_code == 403
    assert owner.delete(f"mailboxes/{mid}").status_code == 204
    with owner.ctx():
        assert not MailboxToken.objects.exists()
        assert Mailbox.objects.get(id=mid).status == "disconnected"


def test_plan_limit_and_duplicates(owner):
    assert owner.post("mailboxes/sandbox", {"email": "one@a.test"}).status_code == 201
    assert owner.post("mailboxes/sandbox", {"email": "one@a.test"}).status_code == 409
    assert owner.post("mailboxes/sandbox", {"email": "two@a.test"}).status_code == 201
    assert owner.post("mailboxes/sandbox", {"email": "three@a.test"}).json()["error"]["code"] == "cap_reached"


def test_smtp_rejects_private_hosts_and_odd_ports(owner, settings):
    settings.DEBUG = False
    base = {"email": "s@acme.test", "password": "pw"}
    assert owner.post("mailboxes/smtp", {**base, "host": "127.0.0.1"}).status_code == 400
    assert owner.post("mailboxes/smtp", {**base, "host": "10.0.0.5"}).status_code == 400
    assert owner.post("mailboxes/smtp", {**base, "host": "mail.test", "port": 6379}).status_code == 400


def test_oauth_flow_with_pkce(owner, outsider, monkeypatch):
    assert owner.post("mailboxes/oauth/google/start").json()["error"]["code"] == "provider_not_configured"
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "cid")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "csecret")
    url = owner.post("mailboxes/oauth/google/start").json()["data"]["authorization_url"]
    query = parse_qs(urlparse(url).query)
    assert query["code_challenge_method"] == ["S256"]
    seen = {}

    def token(provider, data):
        seen.update(data)
        return {"access_token": "at-secret", "refresh_token": "rt-secret", "expires_in": 3600, "scope": "a b"}

    monkeypatch.setattr(services, "_token_request", token)
    monkeypatch.setattr(services, "_account_email", lambda provider, t: "me@gmail.test")
    callback = f"/api/v1/oauth/callback?code=abc&state={query['state'][0]}"
    assert outsider.client.get(callback).status_code == 403
    res = owner.client.get(callback)
    assert res.status_code == 302 and "connected=1" in res["Location"], res.content
    assert len(seen["code_verifier"]) > 40
    assert owner.client.get("/api/v1/oauth/callback?code=a&state=forged").status_code == 400
    with owner.ctx():
        box = Mailbox.objects.get(email="me@gmail.test")
        assert services.secret_for(box) == {"access_token": "at-secret"}
        MailboxToken.objects.update(expires_at=timezone.now())
        assert services.secret_for(box) == {"access_token": "at-secret"} and seen["grant_type"] == "refresh_token"
        assert transports.transport_for(box, "x@y.test").name == "sandbox"  # live sending is off


def test_smtp_transport_outcomes(monkeypatch):
    import smtplib
    from email.message import EmailMessage

    message = EmailMessage()
    message["Message-ID"] = "<m@x>"
    box = Mailbox(email="a@x.test", smtp_config={"host": "h", "port": 587, "username": "u"})

    class Client:
        error = None

        def sendmail(self, *a):
            if self.error:
                raise self.error

        def quit(self):
            pass

    client = Client()
    monkeypatch.setattr(transports, "smtp_connect", lambda c, p: client)
    send = lambda: transports.SMTPTransport().send(box, {"password": "p"}, message, "b@y.test")  # noqa: E731
    assert send() == "<m@x>"
    client.error = smtplib.SMTPDataError(451, b"later")
    with pytest.raises(transports.NotSent) as caught:
        send()
    assert caught.value.retryable
    client.error = smtplib.SMTPRecipientsRefused({"b@y.test": (550, b"no")})
    with pytest.raises(transports.NotSent) as caught:
        send()
    assert caught.value.bounce and not caught.value.retryable
    client.error = smtplib.SMTPServerDisconnected("gone")  # unknown outcome: must not look retryable
    with pytest.raises(smtplib.SMTPServerDisconnected):
        send()


def test_health_summary_and_factory_mailbox(owner):
    with owner.ctx():
        ws = factory.ready_workspace(owner.workspace)
        factory.mailbox(ws, owner.user)
        assert services.health_summary(ws)[0]["status"] == "active"
        assert len(services.active_mailboxes(ws)) == 1
