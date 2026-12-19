"""Exceptions raised by the SDK.

Every failure is a :class:`WorldNexusError`. Answers from the API with an error
status become an :class:`ApiError` (or a subclass for the common cases) carrying
the server's Problem Details fields; failures to reach the API at all become a
:class:`ApiConnectionError`.
"""

from typing import Any


class WorldNexusError(Exception):
    """Base class for every error this SDK raises."""


class ConfigurationError(WorldNexusError):
    """The client was given an unusable setting (for example a bad base URL)."""


class ApiConnectionError(WorldNexusError):
    """The API could not be reached, timed out, or sent something that is not its API."""


class ApiError(WorldNexusError):
    """The API answered with an error status and (usually) RFC 9457 Problem Details."""

    def __init__(
        self,
        status: int,
        *,
        code: str | None = None,
        title: str | None = None,
        detail: str | None = None,
        request_id: str | None = None,
        # Any: validation error entries as the API sends them ({location, message, type}).
        errors: list[dict[str, Any]] | None = None,
    ) -> None:
        self.status = status
        self.code = code
        self.title = title
        self.detail = detail
        self.request_id = request_id
        self.errors = errors or []
        message = detail or title or f"HTTP {status}"
        suffix = f" (code {code}, request {request_id})" if code or request_id else ""
        super().__init__(f"{status}: {message}{suffix}")


class AuthenticationError(ApiError):
    """401: the API key is missing, unknown or revoked."""


class NotFoundError(ApiError):
    """404: the resource does not exist (or the instance does not offer it)."""


class ValidationError(ApiError):
    """422: a parameter was rejected; see ``errors``."""


class RateLimitError(ApiError):
    """429: the rate limit was exceeded and retries ran out. See ``retry_after``."""

    def __init__(self, status: int, *, retry_after: float | None = None, **kwargs: Any) -> None:
        super().__init__(status, **kwargs)
        self.retry_after = retry_after


class ServerError(ApiError):
    """5xx: the API failed; retries ran out."""


def error_for_status(status: int) -> type[ApiError]:
    """The most specific :class:`ApiError` subclass for an HTTP status."""
    if status == 401:
        return AuthenticationError
    if status == 404:
        return NotFoundError
    if status == 422:
        return ValidationError
    if status == 429:
        return RateLimitError
    if status >= 500:
        return ServerError
    return ApiError
