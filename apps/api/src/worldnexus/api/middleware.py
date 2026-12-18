"""Request ID and access-log middleware (pure ASGI, ADR-0016).

- Accepts a well-formed incoming ``X-Request-ID`` (so IDs can be correlated
  across a proxy) or generates a new one.
- Exposes it to logs and error bodies via a context variable, and returns it
  in the ``X-Request-ID`` response header.
- Writes one structured access record per request.
- Renders unhandled exceptions as a 500 Problem Details response.
"""

import logging
import re
import time
import uuid
from typing import Final

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from worldnexus.api.errors import internal_error_response
from worldnexus.core.request_context import reset_request_id, set_request_id

REQUEST_ID_HEADER: Final = "X-Request-ID"
# Incoming IDs are untrusted: bounded length, conservative alphabet.
_VALID_REQUEST_ID: Final = re.compile(r"^[A-Za-z0-9._-]{1,128}$")

access_logger = logging.getLogger("worldnexus.access")
error_logger = logging.getLogger("worldnexus.errors")


def resolve_request_id(incoming: str | None) -> str:
    """Return ``incoming`` if it is well formed, else a new random ID."""
    if incoming is not None and _VALID_REQUEST_ID.fullmatch(incoming):
        return incoming
    return uuid.uuid4().hex


class RequestContextMiddleware:
    """Assign a request ID, log the request and catch unhandled errors."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        incoming = None
        for name, value in scope["headers"]:
            if name == b"x-request-id":
                incoming = value.decode("latin-1")
                break
        request_id = resolve_request_id(incoming)
        token = set_request_id(request_id)
        started = time.perf_counter()
        status_code = 500
        response_started = False

        async def send_with_request_id(message: Message) -> None:
            nonlocal status_code, response_started
            if message["type"] == "http.response.start":
                response_started = True
                status_code = message["status"]
                MutableHeaders(scope=message)[REQUEST_ID_HEADER] = request_id
            await send(message)

        try:
            await self.app(scope, receive, send_with_request_id)
        except Exception:
            error_logger.exception("unhandled exception")
            if response_started:
                raise  # nothing sensible can be sent any more; let the server close it
            response = internal_error_response(scope["path"])
            await response(scope, receive, send_with_request_id)
        finally:
            access_logger.info(
                "request",
                extra={
                    "fields": {
                        "method": scope["method"],
                        # Path only: query strings can carry tokens.
                        "path": scope["path"],
                        "status": status_code,
                        "duration_ms": round((time.perf_counter() - started) * 1000, 2),
                    }
                },
            )
            reset_request_id(token)
