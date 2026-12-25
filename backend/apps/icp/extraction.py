"""WebsiteExtractionService (FR-ICP-01, FR-ENR-11). All page content is untrusted data."""
import hashlib
import re
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from shared import safehttp
from shared.errors import Invalid, ProviderUnavailable

MAX_PAGES = 4
MAX_CHARS = 20_000
_INTERESTING = re.compile(r"about|product|solution|customer|industr|platform|service|pricing|who-we", re.I)


def html_to_text(html):
    soup = BeautifulSoup(html, "html.parser")
    title = soup.title.get_text(" ", strip=True) if soup.title else ""
    meta = soup.find("meta", attrs={"name": "description"})
    description = (meta.get("content") or "") if meta else ""
    links = [a.get("href") for a in soup.find_all("a", href=True)]
    for tag in soup(["script", "style", "noscript", "svg", "template", "iframe"]):
        tag.decompose()
    text = " ".join(soup.get_text(" ", strip=True).split())
    return title[:300], " ".join(f"{description} {text}".split())[:MAX_CHARS], links


def fetch_page(url):
    """One page, honouring robots.txt. Returns dict(status, url, title, text, links, hash)."""
    empty = {"url": url, "title": "", "text": "", "links": [], "hash": ""}
    try:
        safehttp.validate_url(url)
        if not safehttp.allowed_by_robots(url):
            return {**empty, "status": "blocked_robots"}
        status, headers, body, final = safehttp.request("GET", url)
    except Invalid:
        return {**empty, "status": "rejected"}
    except ProviderUnavailable:
        return {**empty, "status": "unreachable"}
    kind = (headers.get("content-type") or "").lower()
    if status != 200:
        return {**empty, "status": f"http_{status}"}
    if kind and "html" not in kind and "text/plain" not in kind:
        return {**empty, "status": "not_text"}
    charset = re.search(r"charset=([\w-]+)", kind)
    try:
        html = body.decode(charset.group(1) if charset else "utf-8", "replace")
    except LookupError:
        html = body.decode("utf-8", "replace")
    title, text, links = html_to_text(html)
    return {"status": "ok", "url": final, "title": title, "text": text, "links": links,
            "hash": hashlib.sha256(text.encode()).hexdigest()}


def fetch_site(url, max_pages=MAX_PAGES):
    """Home page plus a few same-host pages describing products and customers."""
    if "://" not in url:
        url = f"https://{url}"
    first = fetch_page(url)
    pages = [first]
    if first["status"] != "ok":
        return pages
    host = urlparse(first["url"]).hostname
    seen = {first["url"].rstrip("/")}
    for href in first["links"]:
        target = urljoin(first["url"], href).split("#")[0]
        parsed = urlparse(target)
        if len(pages) >= max_pages:
            break
        if (parsed.scheme in ("http", "https") and parsed.hostname == host and target.rstrip("/") not in seen
                and _INTERESTING.search(parsed.path or "")):
            seen.add(target.rstrip("/"))
            page = fetch_page(target)
            if page["status"] == "ok":
                pages.append(page)
    return pages
