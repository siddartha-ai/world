"""Domain-free application error type.

Services raise :class:`AppError` subclasses instead of HTTP exceptions; the API
layer renders them as RFC 9457 Problem Details. Messages in ``detail`` are
shown to clients, so they must never contain secrets or internal details.
"""

from typing import ClassVar


class AppError(Exception):
    """Base class for errors that map to a client-facing problem response."""

    status_code: ClassVar[int] = 500
    title: ClassVar[str] = "Internal Server Error"
    # A stable, machine-readable identifier; becomes the problem "code" member.
    code: ClassVar[str] = "internal_error"

    def __init__(self, detail: str | None = None, *, headers: dict[str, str] | None = None) -> None:
        super().__init__(detail or self.title)
        self.detail = detail
        # Response headers to send with the problem (e.g. Retry-After); never secrets.
        self.headers = headers
