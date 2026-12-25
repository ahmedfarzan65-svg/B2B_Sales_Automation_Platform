"""Parse untrusted inbound RFC 822 mail (FR-INB-02, FR-SND-06)."""
import email
import html
import re
from email import policy
from email.utils import getaddresses, parsedate_to_datetime

from django.utils import timezone

MSG_ID = re.compile(r"<[^<>\s]{1,240}>")


def _text(message):
    part = message.get_body(preferencelist=("plain", "html"))
    if part is None:
        return ""
    try:
        content = part.get_content()
    except (LookupError, ValueError):
        content = part.get_payload(decode=True).decode("utf-8", "replace")
    if part.get_content_type() == "text/html":
        content = re.sub(r"(?is)<(script|style).*?</\1>", " ", content)
        content = re.sub(r"(?i)<br\s*/?>|</p>|</div>", "\n", content)
        content = html.unescape(re.sub(r"<[^>]+>", "", content))
    return content.replace("\x00", "")[:20000]


def _header(message, name):
    try:
        return " ".join(str(message.get(name, "")).split()).replace("\x00", "")
    except (ValueError, IndexError):  # malformed header
        return ""


def _report(message):
    """('hard_bounce'|'soft_bounce'|'complaint'|'', ids of the original message)."""
    kind, ids = "", []
    report = str(message.get_param("report-type") or "").lower()
    sender = _header(message, "From").lower()
    for part in message.walk():
        ctype = part.get_content_type()
        if ctype == "message/delivery-status":
            status = str(part.as_string())
            if re.search(r"Status:\s*5\.", status):
                kind = "hard_bounce"
            elif re.search(r"Status:\s*4\.", status):
                kind = "soft_bounce"
        elif ctype == "message/feedback-report":
            kind = "complaint"
        if ctype in ("message/rfc822", "text/rfc822-headers", "message/delivery-status", "message/feedback-report"):
            ids += MSG_ID.findall(part.as_string())
    if not kind and report == "feedback-report":
        kind = "complaint"
    if not kind and ("mailer-daemon" in sender or "postmaster@" in sender):
        body = _text(message)
        kind = "soft_bounce" if re.search(r"\b4\.\d\.\d\b|temporar", body, re.I) else "hard_bounce"
        ids += MSG_ID.findall(body)
    return kind, ids


def parse(raw):
    message = email.message_from_bytes(raw, policy=policy.default)
    sender = getaddresses([_header(message, "From")])
    recipients = getaddresses([_header(message, "To"), _header(message, "Cc")])
    try:
        received = parsedate_to_datetime(_header(message, "Date"))
        if received.tzinfo is None or received > timezone.now():
            received = timezone.now()
    except (TypeError, ValueError):
        received = timezone.now()
    ids = MSG_ID.findall(_header(message, "Message-ID"))
    report, report_ids = _report(message)
    auto = _header(message, "Auto-Submitted").lower()
    return {
        "message_id": ids[0] if ids else "",
        "in_reply_to": next(iter(MSG_ID.findall(_header(message, "In-Reply-To"))), ""),
        "references": MSG_ID.findall(_header(message, "References"))[-20:],
        "from_email": (sender[0][1] if sender else "").lower()[:254],
        "to": [a.lower() for _, a in recipients if a][:20],
        "subject": _header(message, "Subject")[:300],
        "body": _text(message),
        "received_at": received,
        "auto_submitted": auto.startswith("auto-replied") or bool(_header(message, "X-Autoreply")),
        "report": report,
        "report_ids": report_ids,
    }
