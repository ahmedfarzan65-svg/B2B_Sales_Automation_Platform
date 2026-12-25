"""SPF, DKIM and DMARC checks with the exact records to publish (FR-MBX-03/04, RFC 7208, 6376, 9989)."""
import re

import dns.exception
import dns.resolver

SPF_INCLUDE = {"google": "_spf.google.com", "microsoft": "spf.protection.outlook.com"}
DKIM_HINT = {
    "google": "Generate the key in Google Admin > Apps > Gmail > Authenticate email, then publish the TXT it shows.",
    "microsoft": "Enable DKIM in Microsoft Defender > Email authentication; publish the two CNAME records it shows.",
    "smtp": "Ask your mail provider for the DKIM public key for this selector.",
    "sandbox": "Sandbox mailboxes do not send real mail; ask your provider for a DKIM key before going live.",
}
DOMAIN_RE = re.compile(r"^(?=.{4,253}$)([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")


class LookupFailed(Exception):
    pass


def txt(name):
    """TXT strings at `name` ([] when none). Raises LookupFailed when DNS itself cannot be queried."""
    try:
        answer = dns.resolver.resolve(name, "TXT", lifetime=5)
    except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer):
        return []
    except dns.exception.DNSException as exc:
        raise LookupFailed(type(exc).__name__)
    return [b"".join(r.strings).decode("utf-8", "replace") for r in answer]


def check_spf(domain, provider):
    records = [t for t in txt(domain) if t.lower().split(" ")[0] == "v=spf1"]
    include = SPF_INCLUDE.get(provider)
    recommended = f"v=spf1 include:{include or '<your-mail-provider-spf-host>'} ~all"
    if not records:
        return "fail", records, recommended, "No SPF record found."
    if len(records) > 1:
        return "fail", records, recommended, "More than one SPF record; merge them into one."
    record = records[0].lower()
    if re.search(r"(^|\s)\+?all(\s|$)", record):
        return "fail", records, recommended, "'+all' lets anyone send as your domain."
    if include and f"include:{include}" not in record and "redirect=" not in record:
        return "fail", records, records[0].replace("v=spf1", f"v=spf1 include:{include}", 1), \
            f"The record does not authorise {include}."
    return "pass", records, records[0], "SPF authorises your mail provider."


def check_dkim(domain, selector, provider):
    host = f"{selector}._domainkey.{domain}"
    records = [t for t in txt(host) if "p=" in t]
    recommended = "v=DKIM1; k=rsa; p=<public key from your mail provider>"
    key = re.search(r"p=([^;]*)", records[0]) if records else None
    if key and key.group(1).strip():
        return "pass", records, records[0], "DKIM public key is published."
    return "fail", records, recommended, ("The key is revoked (empty p=)." if records else DKIM_HINT[provider])


def check_dmarc(domain):
    """RFC 9989 DNS tree walk: the nearest record at the domain or a parent applies (max 8 queries)."""
    labels = domain.split(".")
    recommended = f"v=DMARC1; p=none; rua=mailto:dmarc-reports@{domain}"
    for i in range(min(len(labels) - 1, 8)):
        name = ".".join(labels[i:])
        records = [t for t in txt(f"_dmarc.{name}") if t.replace(" ", "").lower().startswith("v=dmarc1")]
        if not records:
            continue
        if len(records) > 1:
            return "fail", records, recommended, "More than one DMARC record."
        tags = dict(part.strip().split("=", 1) for part in records[0].split(";") if "=" in part)
        tags = {k.strip().lower(): v.strip().lower() for k, v in tags.items()}
        policy = (tags.get("sp") if i else None) or tags.get("p")
        if policy in ("none", "quarantine", "reject"):
            where = "" if i == 0 else f" (inherited from {name})"
            return "pass", records, records[0], f"DMARC policy is '{policy}'{where}."
        return "fail", records, recommended, "The record has no valid p= policy."
    return "fail", [], recommended, "No DMARC record found."


def check_domain(domain, selector, provider):
    """Returns (statuses, records). Lookup errors are 'unknown', never 'fail'."""
    checks = {
        "spf": (domain, lambda: check_spf(domain, provider)),
        "dkim": (f"{selector}._domainkey.{domain}", lambda: check_dkim(domain, selector, provider)),
        "dmarc": (f"_dmarc.{domain}", lambda: check_dmarc(domain)),
    }
    statuses, records = {}, {}
    for key, (host, run) in checks.items():
        try:
            status, found, recommended, message = run()
        except LookupFailed as exc:
            status, found, recommended, message = "unknown", [], "", f"DNS lookup failed ({exc}). Try again."
        statuses[key] = status
        records[key] = {"type": "TXT", "host": host, "found": found, "recommended": recommended, "message": message}
    return statuses, records
