"""ProviderAdapter implementations (FR-ENR-01, FR-ENR-09, FR-ENR-11).

Every adapter maps a vendor response to the common schema {field: value}. Without a stored key the paid
providers are replaced by deterministic sandbox adapters whose name ends in `-sandbox` and whose data uses
reserved, never-deliverable values. Vendor hosts are fixed; only the crawler visits user-supplied domains.
"""
import hashlib
import re
from dataclasses import dataclass, field
from decimal import Decimal

import requests

from apps.icp.services import extract_company_facts

from .verification import is_reserved_domain

FIELDS = ("verified_email", "phone", "job_title", "seniority", "linkedin_url", "company_size", "industry",
          "geography", "revenue_band", "tech_stack", "description")
PAID = ("apollo", "hunter", "pdl")
DEFAULT_ORDER = ("apollo", "hunter", "pdl", "crawler")
PRICES = {"apollo": Decimal("0.03"), "hunter": Decimal("0.02"), "pdl": Decimal("0.10"), "crawler": Decimal("0")}
SUPPORTS = {
    "apollo": ("verified_email", "phone", "job_title", "seniority", "linkedin_url", "company_size", "industry",
               "geography"),
    "hunter": ("verified_email", "job_title", "linkedin_url", "phone"),
    "pdl": ("verified_email", "phone", "job_title", "seniority", "linkedin_url", "company_size", "industry",
            "geography", "revenue_band"),
    "crawler": ("description", "tech_stack", "industry"),
}


class ProviderError(Exception):
    """Permanent failure for this lookup (bad key, bad request)."""


class RetryableError(ProviderError):
    def __init__(self, message, retry_after=None):
        super().__init__(message)
        self.retry_after = retry_after


@dataclass
class Lookup:
    fields: dict = field(default_factory=dict)
    email_status: str | None = None  # when the vendor verified the address itself
    confidence: float = 0.8


def _http(method, url, **kw):
    try:
        res = requests.request(method, url, timeout=15, allow_redirects=False, **kw)
    except requests.RequestException as exc:
        raise RetryableError(f"network error: {type(exc).__name__}")
    if res.status_code == 404:
        return {}
    if res.status_code == 429 or res.status_code >= 500:
        after = res.headers.get("retry-after", "")
        raise RetryableError(f"HTTP {res.status_code}", float(after) if after.isdigit() else None)
    if res.status_code >= 300:
        raise ProviderError(f"HTTP {res.status_code}")
    try:
        return res.json()
    except ValueError:
        raise ProviderError("invalid JSON response")


def _clean(values):
    return {k: v for k, v in values.items() if v not in (None, "", [], {}) and k in FIELDS}


class Adapter:
    sandbox = False

    def __init__(self, name, secret=None):
        self.name, self.secret = name, secret
        self.base = name
        self.price = PRICES[name]
        self.supports = SUPPORTS[name]


class Apollo(Adapter):
    def lookup(self, s):
        body = {k: v for k, v in {"first_name": s.get("first_name"), "last_name": s.get("last_name"),
                                  "email": s.get("email"), "domain": s.get("domain"),
                                  "organization_name": s.get("company_name")}.items() if v}
        person = _http("POST", "https://api.apollo.io/api/v1/people/match", json=body,
                       headers={"X-Api-Key": self.secret}).get("person") or {}
        org = person.get("organization") or {}
        status = {"verified": "valid", "likely to engage": "valid", "unverified": "risky",
                  "invalid": "invalid"}.get(str(person.get("email_status", "")).lower())
        phones = person.get("phone_numbers") or []
        return Lookup(_clean({
            "verified_email": person.get("email"),
            "phone": phones[0].get("sanitized_number") if phones else None,
            "job_title": person.get("title"), "seniority": person.get("seniority"),
            "linkedin_url": person.get("linkedin_url"), "company_size": org.get("estimated_num_employees"),
            "industry": org.get("industry"), "geography": person.get("country")}), status, 0.85)


class Hunter(Adapter):
    def lookup(self, s):
        if not (s.get("domain") and s.get("first_name") and s.get("last_name")):
            return Lookup()
        data = _http("GET", "https://api.hunter.io/v2/email-finder",
                     params={"domain": s["domain"], "first_name": s["first_name"], "last_name": s["last_name"]},
                     headers={"X-API-KEY": self.secret}).get("data") or {}
        verification = (data.get("verification") or {}).get("status")
        status = {"valid": "valid", "accept_all": "risky", "unknown": "unknown",
                  "invalid": "invalid"}.get(verification)
        return Lookup(_clean({"verified_email": data.get("email"), "job_title": data.get("position"),
                              "phone": data.get("phone_number"), "linkedin_url": data.get("linkedin_url")}),
                      status, min(max((data.get("score") or 50) / 100, 0), 1))


class PeopleDataLabs(Adapter):
    def lookup(self, s):
        params = {k: v for k, v in {"email": s.get("email"), "first_name": s.get("first_name"),
                                    "last_name": s.get("last_name"), "company": s.get("domain")
                                    or s.get("company_name"), "profile": s.get("linkedin_url")}.items() if v}
        body = _http("GET", "https://api.peopledatalabs.com/v5/person/enrich", params=params,
                     headers={"X-Api-Key": self.secret})
        d = body.get("data") or {}
        levels = d.get("job_title_levels") or []
        phone = d.get("mobile_phone")
        return Lookup(_clean({
            "verified_email": d.get("work_email") if isinstance(d.get("work_email"), str) else None,
            "phone": phone if isinstance(phone, str) else None, "job_title": d.get("job_title"),
            "seniority": levels[0] if levels else None, "linkedin_url": d.get("linkedin_url"),
            "company_size": d.get("job_company_employee_count"), "industry": d.get("job_company_industry"),
            "geography": d.get("location_country"), "revenue_band": d.get("job_company_inferred_revenue")}),
            None, min(max((body.get("likelihood") or 6) / 10, 0), 1))


class Crawler(Adapter):
    """Public company pages only, honouring robots.txt through shared.safehttp."""

    def lookup(self, s):
        if not s.get("domain"):
            return Lookup()
        return Lookup(_clean(extract_company_facts(s["domain"])), None, 0.5)


def _digest(*parts):
    return int.from_bytes(hashlib.sha256("|".join(parts).encode()).digest()[:8], "big")


class Sandbox(Adapter):
    """Deterministic stand-in. The same subject always gets the same answer."""
    sandbox = True
    HIT_RATE = {"apollo": 70, "hunter": 60, "pdl": 55}

    def __init__(self, name):
        super().__init__(name)
        self.name = f"{name}-sandbox"

    def lookup(self, s):
        key = (s.get("email") or f"{s.get('first_name')}.{s.get('last_name')}@{s.get('domain')}").lower()
        out = {}
        for name in self.supports:
            seed = _digest(self.base, key, name)
            if seed % 100 >= self.HIT_RATE[self.base]:
                continue
            value = self._value(name, s, seed)
            if value not in (None, ""):
                out[name] = value
        return Lookup(out, None, 0.6)

    def _value(self, name, s, seed):
        def pick(options):
            return options[(seed // 100) % len(options)]
        slug = re.sub(r"[^a-z0-9.]", "", f"{s.get('first_name', '')}.{s.get('last_name', '')}".lower()).strip(".")
        domain = s.get("domain") or "sandbox-company"
        if name == "verified_email":
            if not slug:
                return None
            return f"{slug}@{domain}" if is_reserved_domain(domain) else f"{slug}@{domain}.example"
        if name == "phone":
            return f"+1 202 555 01{seed % 100:02d}"  # reserved fictional range
        if name == "linkedin_url":
            return f"https://www.linkedin.com.example/in/sandbox-{slug}" if slug else None
        return pick({
            "job_title": ["VP Sales", "Head of Marketing", "Operations Director", "Chief Technology Officer"],
            "seniority": ["vp", "head", "director", "c_level"],
            "company_size": [25, 80, 220, 650, 1800],
            "industry": ["Software", "Financial Services", "Logistics", "Healthcare"],
            "geography": ["United States", "United Kingdom", "Germany", "Pakistan"],
            "revenue_band": ["$1M-$10M", "$10M-$50M", "$50M-$250M"],
        }[name])


ADAPTERS = {"apollo": Apollo, "hunter": Hunter, "pdl": PeopleDataLabs}


def build(name, secret):
    if name == "crawler":
        return Crawler("crawler")
    return ADAPTERS[name](name, secret) if secret else Sandbox(name)
