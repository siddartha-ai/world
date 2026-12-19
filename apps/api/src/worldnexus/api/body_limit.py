"""Request body size limit (pure ASGI; security audit 2026-12, finding WN-SEC-03).

Uvicorn and Starlette accept request bodies of any size and FastAPI reads a JSON
body into memory whole, so one large ``POST`` could exhaust the API's memory.
Bodies larger than ``MAX_REQUEST_BODY_BYTES`` are refused with 413: up front when
``Content-Length`` says so, otherwise as soon as a streamed body passes the limit.
"""

from typing import Final

from starlette.exceptions import HTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from worldnexus.api.errors import problem_response

_DETAIL: Final = "The request body is larger than this API accepts ({limit} bytes)."


class BodyTooLargeError(HTTPException):
    def __init__(self, limit: int) -> None:
        super().__init__(status_code=413, detail=_DETAIL.format(limit=limit))


class BodySizeLimitMiddleware:
    def __init__(self, app: ASGIApp, *, max_bytes: int) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        for name, value in scope["headers"]:
            if name == b"content-length":
                declared = value.decode("latin-1").strip()
                if not declared.isdigit() or int(declared) > self.max_bytes:
                    response = problem_response(
                        status_code=413 if declared.isdigit() else 400,
                        path=scope["path"],
                        detail=_DETAIL.format(limit=self.max_bytes)
                        if declared.isdigit()
                        else "Invalid Content-Length header.",
                    )
                    await response(scope, receive, send)
                    return
                break

        received = 0

        async def limited_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > self.max_bytes:
                    # An HTTPException, so FastAPI renders it as Problem Details.
                    raise BodyTooLargeError(self.max_bytes)
            return message

        await self.app(scope, limited_receive, send)
