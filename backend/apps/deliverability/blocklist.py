"""DNS blocklist (DNSBL) lookups for sending domains (blueprint 18.2, RFC 5782).

The resolver is a plain function `name -> [IPv4 strings]`, so tests inject one and never touch the network.
A list that does not answer its own test entry is reported as "unknown", never as clean: public resolvers are
often refused by list operators, which would otherwise look like a clean result.
"""
import ipaddress

import dns.exception
import dns.resolver

# zone -> a name that the list is documented to always contain (its test point)
DOMAIN_ZONES = {"dbl.spamhaus.org": "dbltest.com", "multi.surbl.org": "surbl-org-permanent-test-point.com"}
IP_ZONES = {"zen.spamhaus.org": "2.0.0.127", "bl.spamcop.net": "2.0.0.127"}
ERROR_ANSWERS = {"multi.surbl.org": {"127.0.0.1"}, "dbl.spamhaus.org": {"127.0.1.255"}}
# Spamhaus PBL: "this range should not send directly". Normal for web hosts, so it is not a listing.
IGNORED_ANSWERS = {"zen.spamhaus.org": {"127.0.0.10", "127.0.0.11"}}
MAX_IPS = 4


class LookupFailed(Exception):
    pass


def system_resolver(name):
    try:
        answer = dns.resolver.resolve(name, "A", lifetime=4)
    except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer):
        return []
    except dns.exception.DNSException as exc:
        raise LookupFailed(type(exc).__name__)
    return [r.address for r in answer]


def _query(name, zone, resolve):
    """Returns (status, codes) for one name on one list."""
    try:
        answers = resolve(f"{name}.{zone}")
    except LookupFailed:
        return "unknown", []
    # 127.255.255.x (Spamhaus) and non-loopback answers (hijacking resolvers) are errors, not listings.
    if any(not a.startswith("127.") or a.startswith("127.255.") or a in ERROR_ANSWERS.get(zone, ()) for a in answers):
        return "unknown", answers
    listed = [a for a in answers if a not in IGNORED_ANSWERS.get(zone, ())]
    return ("listed", listed) if listed else ("clear", [])


def _public_ips(domain, resolve):
    try:
        found = resolve(domain)
    except LookupFailed:
        return []
    return [ip for ip in found if ipaddress.ip_address(ip).is_global][:MAX_IPS]


def check(domain, resolve=None):
    """{"status": listed|unknown|clear, "results": [{zone, target, status, codes}]}"""
    resolve = resolve or system_resolver
    targets = [(zone, canary, domain, domain) for zone, canary in DOMAIN_ZONES.items()]
    targets += [(zone, canary, ".".join(reversed(ip.split("."))), ip)
                for ip in _public_ips(domain, resolve) for zone, canary in IP_ZONES.items()]
    usable, results = {}, []
    for zone, canary, name, target in targets:
        if zone not in usable:
            usable[zone] = _query(canary, zone, resolve)[0] == "listed"
        status, codes = _query(name, zone, resolve) if usable[zone] else ("unknown", [])
        results.append({"zone": zone, "target": target, "status": status, "codes": codes})
    found = {r["status"] for r in results}
    overall = "listed" if "listed" in found else "unknown" if "unknown" in found else "clear"
    return {"status": overall, "results": results}
