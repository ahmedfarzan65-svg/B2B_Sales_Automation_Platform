"""SSRF-safe fetching of user supplied URLs: public addresses only, IP pinned, size and redirect limits."""
import ipaddress
import socket
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import urllib3

from .errors import Invalid, ProviderUnavailable

USER_AGENT = "ProspectFlowBot/1.0"


def _public_ip(host, port):
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror:
        raise Invalid(f"Could not resolve {host}.")
    addresses = [ipaddress.ip_address(i[4][0].split("%")[0]) for i in infos]
    if not addresses or any(not a.is_global or a.is_multicast for a in addresses):
        raise Invalid("That address is not a public website.")
    return str(addresses[0])


def validate_url(url):
    u = urlparse(url)
    if u.scheme not in ("http", "https") or not u.hostname or u.username:
        raise Invalid("Enter a public http or https URL.")
    try:
        port = u.port or (443 if u.scheme == "https" else 80)
    except ValueError:
        raise Invalid("Enter a public http or https URL.")
    if port not in (80, 443):
        raise Invalid("Only ports 80 and 443 are allowed.")
    return u, port, _public_ip(u.hostname, port)


def request(method, url, *, body=None, headers=None, max_bytes=1_000_000, timeout=8, redirects=3):
    """Returns (status, headers, bytes, final_url)."""
    for _ in range(redirects + 1):
        u, port, ip = validate_url(url)
        kwargs = dict(host=ip, port=port, timeout=urllib3.Timeout(total=timeout), retries=False)
        if u.scheme == "https":
            pool = urllib3.HTTPSConnectionPool(server_hostname=u.hostname, assert_hostname=u.hostname, **kwargs)
        else:
            pool = urllib3.HTTPConnectionPool(**kwargs)
        path = (u.path or "/") + (f"?{u.query}" if u.query else "")
        try:
            res = pool.urlopen(method, path, body=body, redirect=False, preload_content=False,
                               assert_same_host=False,
                               headers={"Host": u.netloc, "User-Agent": USER_AGENT, **(headers or {})})
            if res.status in (301, 302, 303, 307, 308) and res.headers.get("location") and method == "GET":
                url = urljoin(url, res.headers["location"])
                continue
            data = res.read(max_bytes + 1, decode_content=True)
            return res.status, res.headers, data[:max_bytes], url
        except urllib3.exceptions.HTTPError as exc:
            raise ProviderUnavailable(f"Could not fetch {u.hostname}: {type(exc).__name__}.")
        finally:
            pool.close()
    raise Invalid("Too many redirects.")


def allowed_by_robots(url):
    u = urlparse(url)
    try:
        status, _, data, _ = request("GET", f"{u.scheme}://{u.netloc}/robots.txt", max_bytes=200_000)
    except (Invalid, ProviderUnavailable):
        return True
    if status != 200:
        return True
    parser = RobotFileParser()
    parser.parse(data.decode("utf-8", "replace").splitlines())
    return parser.can_fetch(USER_AGENT, url)
