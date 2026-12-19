"""Request ID and access-log middleware (pure ASGI, ADR-0016).

- Accepts a well-formed incoming ``X-Request-ID`` (so IDs can be correlated
  across a proxy) or generates a new one.
- Exposes it to logs and error bodies via a context variable, and returns it
  in the ``X-Request-ID`` response header.
- Writes one structured access record per request (method, path, matched route,
  status, duration and client label, never the IP address or query string) and
  counts it in the daily usage counters (ADR-0034).
- Renders unhandled exceptions as a 500 Problem Details response.
"""

import logging
import re
import time
import uuid
from datetime import UTC, datetime
from typing import Any, Final

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from worldnexus.api.dependencies import AppResources
from worldnexus.api.errors import internal_error_response
from worldnexus.api.metrics import METRICS_PATH, observe_request, observe_unhandled_error
from worldnexus.api.usage import UNMATCHED, record_usage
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
                headers = MutableHeaders(scope=message)
                headers[REQUEST_ID_HEADER] = request_id
                # The API serves JSON, CSV and event streams, never pages: browsers must
                # not sniff a response into HTML or script (security audit WN-SEC-04).
                headers.setdefault("X-Content-Type-Options", "nosniff")
                headers.setdefault("Referrer-Policy", "no-referrer")
                for name, value in _rate_limit_headers(scope).items():
                    headers.setdefault(name, value)
            await send(message)

        try:
            await self.app(scope, receive, send_with_request_id)
        except Exception as exc:
            error_logger.exception("unhandled exception")
            observe_unhandled_error(exc)
            if response_started:
                raise  # nothing sensible can be sent any more; let the server close it
            response = internal_error_response(scope["path"])
            await response(scope, receive, send_with_request_id)
        finally:
            route = _route_template(scope, status_code)
            client = _client_label(scope)
            elapsed = time.perf_counter() - started
            if route is not None:
                observe_request(scope["method"], route, status_code, elapsed)
            access_logger.info(
                "request",
                extra={
                    "fields": {
                        "method": scope["method"],
                        # Path only: query strings can carry tokens.
                        "path": scope["path"],
                        "route": route,
                        "client": client,
                        "status": status_code,
                        "duration_ms": round(elapsed * 1000, 2),
                    }
                },
            )
            resources = getattr(getattr(scope.get("app"), "state", None), "resources", None)
            # Health probes and metrics scrapes (polled every few seconds) are not usage.
            if (
                isinstance(resources, AppResources)
                and route is not None
                and not route.startswith("/api/v1/health")
                and route != METRICS_PATH
            ):
                await record_usage(
                    resources.redis,
                    day=datetime.now(UTC).date(),
                    client=client,
                    method=scope["method"],
                    route=route,
                    status=status_code,
                )
            reset_request_id(token)


def _route_template(scope: Scope, status_code: int) -> str | None:
    """The matched API route as a path template (``/api/v1/events/{event_id}``);
    UNMATCHED for /api paths that matched no route (404) and None for anything else
    (the OpenAPI document and docs pages), which is not counted.

    Nested routers only know their own part of the path, so the template is rebuilt
    from the request path by putting each path parameter's name back in place of its
    value."""
    path = str(scope.get("path", ""))
    if scope.get("route") is None:
        return UNMATCHED if status_code == 404 and path.startswith("/api/") else None
    params: Any = scope.get("path_params") or {}  # Any: Starlette's converted values
    segments = path.split("/")
    for name, value in params.items():
        text = str(value)
        for index in range(len(segments) - 1, -1, -1):
            if segments[index] == text:
                segments[index] = "{" + str(name) + "}"
                break
    return "/".join(segments)


def _rate_limit_headers(scope: Scope) -> dict[str, str]:
    """RateLimit-* headers the access dependency left for this response (ADR-0034)."""
    state = scope.get("state")
    found = state.get("rate_limit_headers") if isinstance(state, dict) else None
    return found if isinstance(found, dict) else {}


def _client_label(scope: Scope) -> str:
    state = scope.get("state")
    label = state.get("client_label") if isinstance(state, dict) else None
    return label if isinstance(label, str) else "anonymous"
