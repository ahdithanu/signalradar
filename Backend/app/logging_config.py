"""Logging for the API and jobs: JSON lines, request IDs, redaction.

- Every record carries `request_id`, read from a context variable that
  RequestContextMiddleware sets for the duration of each HTTP request
  ("-" outside a request, e.g. in jobs).
- Structured fields are passed as `extra={"fields": {...}}` and become
  top-level keys in the JSON line.
- Both formatters run the final message and any traceback through
  `redact()`, so bearer tokens, JWTs, API keys, passwords, database
  passwords and email addresses never reach the log stream. Redaction is a
  safety net; code should still avoid logging secrets and personal data.
"""

from __future__ import annotations

import json
import logging
import re
import sys
from contextvars import ContextVar
from datetime import datetime, timezone

request_id_var: ContextVar[str] = ContextVar("request_id", default="-")

# (pattern, replacement) applied in order.
_REDACTIONS: list[tuple[re.Pattern[str], str]] = [
    # Password inside a database URL: scheme://user:PASSWORD@host
    (
        re.compile(r"(?i)\b((?:postgres(?:ql)?|mysql|redis)(?:\+\w+)?://[^:/\s@]+:)[^@\s]+@"),
        r"\1[REDACTED]@",
    ),
    (re.compile(r"(?i)\b(Bearer\s+)[A-Za-z0-9\-._~+/]+=*"), r"\1[REDACTED]"),
    (re.compile(r"\beyJ[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]*"), "[REDACTED_JWT]"),
    # key=value and key: value in URLs, query strings and plain text
    (
        re.compile(
            r"(?i)\b(api[_-]?key|apikey|access[_-]?token|refresh[_-]?token|token|secret"
            r"|client[_-]?secret|password|passwd|pwd)=([^&\s\"',;]+)"
        ),
        r"\1=[REDACTED]",
    ),
    # "key": "value" in JSON
    (
        re.compile(
            r'(?i)("(?:api[_-]?key|apikey|access[_-]?token|refresh[_-]?token|token|secret'
            r'|client[_-]?secret|password|passwd|pwd)"\s*:\s*")[^"]*(")'
        ),
        r"\1[REDACTED]\2",
    ),
    (re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"), "[REDACTED_EMAIL]"),
]


def redact(text: str) -> str:
    for pattern, replacement in _REDACTIONS:
        text = pattern.sub(replacement, text)
    return text


def _utc_timestamp(record: logging.LogRecord) -> str:
    dt = datetime.fromtimestamp(record.created, tz=timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%S.") + f"{int(record.msecs):03d}Z"


class JsonFormatter(logging.Formatter):
    """One JSON object per line."""

    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "ts": _utc_timestamp(record),
            "level": record.levelname,
            "logger": record.name,
            "msg": redact(record.getMessage()),
            "request_id": getattr(record, "request_id", request_id_var.get()),
        }
        fields = getattr(record, "fields", None)
        if isinstance(fields, dict):
            for key, value in fields.items():
                entry.setdefault(key, value)
        if record.exc_info:
            entry["exc"] = redact(self.formatException(record.exc_info))
        return json.dumps(entry, default=str)


class TextFormatter(logging.Formatter):
    """Readable single-line format for local development."""

    def __init__(self) -> None:
        super().__init__("%(asctime)s %(levelname)s %(name)s [%(request_id)s] %(message)s")

    def format(self, record: logging.LogRecord) -> str:
        if not hasattr(record, "request_id"):
            record.request_id = request_id_var.get()
        text = super().format(record)
        fields = getattr(record, "fields", None)
        if isinstance(fields, dict) and fields:
            text += " " + " ".join(f"{k}={v}" for k, v in fields.items())
        return redact(text)


_base_record_factory = logging.getLogRecordFactory()


def _record_factory(*args, **kwargs) -> logging.LogRecord:
    # Stamp the request ID when the record is created (inside the request),
    # not when a handler formats it.
    record = _base_record_factory(*args, **kwargs)
    record.request_id = request_id_var.get()
    return record


def configure_logging(fmt: str = "json", level: str = "INFO") -> None:
    """Send all logs (app, uvicorn, libraries) to stdout in one format.

    Safe to call more than once: it replaces its own handler.
    """
    logging.setLogRecordFactory(_record_factory)

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter() if fmt == "json" else TextFormatter())
    handler._signal_radar = True  # marks the handler this function owns

    root = logging.getLogger()
    root.handlers = [h for h in root.handlers if not getattr(h, "_signal_radar", False)]
    root.addHandler(handler)
    root.setLevel(level.upper())

    # uvicorn installs its own text handlers before importing the app; route
    # its records through ours instead. (Its access log is replaced by
    # app.access, so start uvicorn with --no-access-log.)
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        uv = logging.getLogger(name)
        uv.handlers = []
        uv.propagate = True

    # httpx logs full request URLs at INFO, which can include provider API
    # keys passed as query parameters.
    logging.getLogger("httpx").setLevel(logging.WARNING)
