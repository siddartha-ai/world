"""Per-request context (the request ID), shared by logging and error handling.

Context variables follow the request across ``await`` points without passing
the value through every function call.
"""

from contextvars import ContextVar

_request_id: ContextVar[str | None] = ContextVar("request_id", default=None)


def get_request_id() -> str | None:
    """Return the current request's ID, or None outside a request."""
    return _request_id.get()


def set_request_id(request_id: str | None) -> object:
    """Set the current request's ID. Returns a token for :func:`reset_request_id`."""
    return _request_id.set(request_id)


def reset_request_id(token: object) -> None:
    """Restore the request ID that was current before :func:`set_request_id`."""
    _request_id.reset(token)  # type: ignore[arg-type]  # token comes from set_request_id
