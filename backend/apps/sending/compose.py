"""Builds the outgoing MIME message (FR-CMP-02/04, FR-SND-09)."""
import html
import re
from email.message import EmailMessage
from email.policy import SMTP
from email.utils import formataddr, formatdate

from django.conf import settings
from django.core import signing

from apps.compliance.services import unsubscribe_token

LINK_RE = re.compile(r"https?://[^\s<>\"')\]]+")
TRACK_SALT = "track"


def public_url(path):
    return f"{settings.PUBLIC_BASE_URL}/api/v1/public/{path}"


def unsubscribe_url(workspace_id, email):
    return public_url(f"unsubscribe/{unsubscribe_token(workspace_id, email)}")


def track_token(job, url=""):
    return signing.dumps({"w": str(job.workspace_id), "j": str(job.id), "u": url}, salt=TRACK_SALT, compress=True)


def read_track_token(token):
    return signing.loads(token, salt=TRACK_SALT)


def one_line(value):
    return " ".join(str(value or "").split())


def footer(ws, unsubscribe, tracking):
    lines = ["--", ws.sender_identity, ws.postal_address, f"Unsubscribe: {unsubscribe}"]
    if tracking:
        lines.append("This message records opens and link clicks.")
    return "\n".join(lines)


def build(ws, job, mailbox, references=""):
    unsubscribe = unsubscribe_url(ws.id, job.to_email)
    track_opens = bool(job.campaign and job.campaign.track_opens)
    track_clicks = bool(job.campaign and job.campaign.track_clicks)
    message = EmailMessage(policy=SMTP)
    message["From"] = formataddr((one_line(mailbox.sender_name), mailbox.email))
    message["To"] = job.to_email
    message["Subject"] = one_line(job.subject)
    message["Date"] = formatdate()
    message["Message-ID"] = job.message_id
    if job.in_reply_to:
        message["In-Reply-To"] = one_line(job.in_reply_to)
        message["References"] = one_line(references or job.in_reply_to)
    message["List-Unsubscribe"] = f"<{unsubscribe}>"
    message["List-Unsubscribe-Post"] = "List-Unsubscribe=One-Click"
    tail = footer(ws, unsubscribe, track_opens or track_clicks)
    message.set_content(f"{job.body}\n\n{tail}\n")
    if track_opens or track_clicks:
        def link(match):
            url = match.group(0).replace("&amp;", "&")
            href = public_url(f"t/c/{track_token(job, url)}") if track_clicks else url
            return f'<a href="{html.escape(href)}">{match.group(0)}</a>'
        body = LINK_RE.sub(link, html.escape(job.body, quote=False))
        tail_html = html.escape(tail, quote=False).replace(
            html.escape(unsubscribe, quote=False), f'<a href="{html.escape(unsubscribe)}">{html.escape(unsubscribe)}</a>')
        pixel = (f'<img src="{public_url(f"t/o/{track_token(job)}.gif")}" width="1" height="1" alt="">'
                 if track_opens else "")
        message.add_alternative(f'<div style="white-space:pre-wrap">{body}\n\n{tail_html}</div>{pixel}',
                                subtype="html")
    return message
