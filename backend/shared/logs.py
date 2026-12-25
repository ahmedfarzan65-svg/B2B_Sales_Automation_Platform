import contextvars
import logging
import re

request_id_var = contextvars.ContextVar("request_id", default="-")

_SECRET = re.compile(r"(?i)(password|secret|token|api[_-]?key|authorization)([\"']?\s*[=:]\s*[\"']?)([^\s\"',&}]+)")


class ContextFilter(logging.Filter):
    def filter(self, record):
        record.request_id = request_id_var.get()
        return True


class RedactFilter(logging.Filter):
    def filter(self, record):
        msg = record.getMessage()
        clean = _SECRET.sub(r"\1\2[redacted]", msg)
        if clean != msg:
            record.msg, record.args = clean, ()
        return True
