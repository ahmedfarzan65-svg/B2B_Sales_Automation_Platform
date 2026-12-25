"""System email (verification, invites). A mail outage must not fail the request that triggered it."""
import logging

from django.conf import settings
from django.core.mail import send_mail

log = logging.getLogger("app")


def send_system(subject, body, to):
    try:
        send_mail(subject, body, settings.SYSTEM_EMAIL_FROM, [to])
    except Exception as exc:
        log.error("system mail failed: %s", type(exc).__name__)
