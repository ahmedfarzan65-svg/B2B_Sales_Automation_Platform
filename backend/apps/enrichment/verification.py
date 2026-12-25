"""Email verification (FR-ENR-04): syntax, role and disposable checks, then MX lookup.

Statuses: valid, risky, invalid, unknown. A mailbox is never probed over SMTP.
"""
import re

import dns.exception
import dns.resolver
from django.conf import settings
from django.core.cache import cache

_SYNTAX = re.compile(r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]{1,64}@"
                     r"([A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,63}$")
ROLE_ACCOUNTS = frozenset("info admin sales support contact hello office team hr jobs careers billing noreply "
                          "no-reply postmaster webmaster abuse marketing help".split())
DISPOSABLE = frozenset("mailinator.com guerrillamail.com 10minutemail.com tempmail.com yopmail.com "
                       "trashmail.com sharklasers.com".split())


def is_reserved_domain(domain):
    """RFC 2606 names that can never belong to a real recipient."""
    return domain.endswith((".example", ".test")) or any(
        domain == d or domain.endswith("." + d) for d in ("example.com", "example.net", "example.org"))


def _lookup(domain):
    """True = accepts mail, False = cannot, None = could not tell."""
    resolver = dns.resolver.Resolver()
    resolver.lifetime = resolver.timeout = 3
    try:
        answers = resolver.resolve(domain, "MX")
        return any(str(r.exchange) != "." for r in answers)  # "." is an explicit null MX
    except dns.resolver.NXDOMAIN:
        return False
    except dns.resolver.NoAnswer:
        try:
            resolver.resolve(domain, "A")
            return True
        except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer):
            return False
        except dns.exception.DNSException:
            return None
    except (dns.exception.DNSException, OSError):
        return None


def has_mail_server(domain):
    key = f"mx:{domain}"
    cached = cache.get(key)
    if cached is None:
        result = _lookup(domain)
        cache.set(key, "unknown" if result is None else result, 300 if result is None else 3600)
        return result
    return None if cached == "unknown" else cached


def verify_email(email):
    """Returns (status, detail)."""
    email = (email or "").strip().lower()
    local, _, domain = email.partition("@")
    if not _SYNTAX.match(email) or ".." in email or local.startswith(".") or local.endswith("."):
        return "invalid", "syntax"
    if is_reserved_domain(domain):
        # Reserved names can never receive mail; they only occur in sandbox and demo data.
        return ("invalid", "reserved domain") if settings.EMAIL_LIVE_SENDING else ("valid", "sandbox domain")
    if domain.endswith((".invalid", ".localhost")):
        return "invalid", "reserved domain"
    if domain in DISPOSABLE:
        return "risky", "disposable address provider"
    mx = has_mail_server(domain)
    if mx is False:
        return "invalid", "domain does not accept mail"
    if mx is None:
        return "unknown", "DNS lookup failed"
    if local in ROLE_ACCOUNTS:
        return "risky", "role address"
    return "valid", "syntax and mail server checks passed"
