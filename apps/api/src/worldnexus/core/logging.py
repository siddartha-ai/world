"""Structured JSON logging on the standard library (ARCHITECTURE.md section 9).

One JSON object per line on stdout. Every record carries the current request
ID when there is one. Pass structured fields with ``extra={"fields": {...}}``.
Never log secrets, tokens or full connection URLs.
"""

import json
import logging
import sys
from datetime import UTC, datetime
from typing import Final

from worldnexus.core.request_context import get_request_id
from worldnexus.core.settings import LogLevel

# Loggers whose own output we replace: uvicorn's access log is superseded by
# the request middleware's access record, which includes the request ID.
_SILENCED_LOGGERS: Final = ("uvicorn.access",)
_ROUTED_LOGGERS: Final = ("uvicorn", "uvicorn.error")
# HTTP client libraries log full request URLs at INFO/DEBUG, and provider API
# keys can travel in query strings. Only their warnings are let through; the
# provider client logs its own requests with the query string removed (ADR-0019).
_URL_LOGGING_LOGGERS: Final = ("httpx2", "httpcore2")
_MAX_MESSAGE_LENGTH: Final = 8_192
_HANDLER_NAME: Final = "worldnexus-json"


class JsonFormatter(logging.Formatter):
    """Render a log record as a single-line JSON object."""

    def format(self, record: logging.LogRecord) -> str:
        message = record.getMessage()
        payload: dict[str, object] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC)
            .isoformat(timespec="milliseconds")
            .replace("+00:00", "Z"),
            "level": record.levelname,
            "logger": record.name,
            "message": message[:_MAX_MESSAGE_LENGTH],
        }
        request_id = get_request_id()
        if request_id is not None:
            payload["request_id"] = request_id
        fields = getattr(record, "fields", None)
        if isinstance(fields, dict):
            for key, value in fields.items():
                payload.setdefault(str(key), value)
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str, ensure_ascii=False)


def configure_logging(level: LogLevel) -> None:
    """Send all application and server logs to stdout as JSON. Idempotent."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    handler.set_name(_HANDLER_NAME)

    root = logging.getLogger()
    # Replace only our own handler, so calling this twice doesn't duplicate
    # output and handlers installed by others (e.g. pytest) keep working.
    for existing in [h for h in root.handlers if h.get_name() == _HANDLER_NAME]:
        root.removeHandler(existing)
    root.addHandler(handler)
    root.setLevel(level.value)

    for name in _ROUTED_LOGGERS:
        server_logger = logging.getLogger(name)
        server_logger.handlers = []
        server_logger.propagate = True
    for name in _SILENCED_LOGGERS:
        silenced = logging.getLogger(name)
        silenced.handlers = []
        silenced.propagate = False
    for name in _URL_LOGGING_LOGGERS:
        logging.getLogger(name).setLevel(logging.WARNING)
