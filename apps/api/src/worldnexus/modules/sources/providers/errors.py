"""Errors raised by providers and the provider HTTP client.

Each error has a stable ``code`` (recorded in provider health and logs) and a
``message`` that is safe to log and to show on the status endpoint: it never
contains credentials, query strings or response bodies.
"""

from typing import ClassVar

from pydantic import BaseModel, ConfigDict


class ResponseIssue(BaseModel):
    """One reason a response or record failed validation (quarantine shape, ADR-0018)."""

    model_config = ConfigDict(frozen=True)

    field: str
    code: str
    message: str


class ProviderError(Exception):
    """Base class. ``retryable`` tells the HTTP client whether another attempt may help."""

    code: ClassVar[str] = "provider_error"
    retryable: ClassVar[bool] = False
    # False for errors that say nothing about the provider's own health.
    counts_as_failure: ClassVar[bool] = True

    def __init__(self, provider: str, message: str) -> None:
        super().__init__(f"{provider}: {message}")
        self.provider = provider
        self.message = message


class ProviderDisabledError(ProviderError):
    code = "provider_disabled"
    counts_as_failure = False


class ProviderNotConfiguredError(ProviderError):
    """A required credential or setting is missing from the environment."""

    code = "provider_not_configured"
    counts_as_failure = False


class HostNotAllowedError(ProviderError):
    """The URL is not HTTPS or its host is not in the provider's allowlist."""

    code = "host_not_allowed"


class ProviderTimeoutError(ProviderError):
    code = "timeout"
    retryable = True


class ProviderConnectionError(ProviderError):
    code = "connection_error"
    retryable = True


class ProviderHTTPError(ProviderError):
    code = "http_error"

    def __init__(self, provider: str, message: str, *, status_code: int) -> None:
        super().__init__(provider, message)
        self.status_code = status_code

    @property
    def retryable_status(self) -> bool:
        return self.status_code in {408, 425, 500, 502, 503, 504}


class ProviderAuthError(ProviderHTTPError):
    """401 or 403: the credential is missing, wrong, expired or lacks the plan's access."""

    code = "auth_failed"


class ProviderRateLimitedError(ProviderError):
    """The provider answered 429, or our own request budget for it is spent.

    ``retry_after_seconds`` is when trying again makes sense, if known.
    """

    code = "rate_limited"
    counts_as_failure = False

    def __init__(
        self,
        provider: str,
        message: str,
        *,
        retry_after_seconds: float | None,
        local_budget: bool,
    ) -> None:
        super().__init__(provider, message)
        self.retry_after_seconds = retry_after_seconds
        # True: refused by our own limiter before any request was sent.
        self.local_budget = local_budget


class ResponseTooLargeError(ProviderError):
    code = "response_too_large"


class InvalidResponseError(ProviderError):
    """The response is not what the provider documents: bad JSON, wrong shape or types."""

    code = "invalid_response"

    def __init__(
        self, provider: str, message: str, *, issues: list[ResponseIssue] | None = None
    ) -> None:
        super().__init__(provider, message)
        self.issues = issues or []


class NormalizationError(ProviderError):
    """One raw record cannot be mapped to the domain format.

    Raised by ``normalize``; the record is rejected (quarantined) and the
    rest of the batch carries on.
    """

    code = "normalization_error"

    def __init__(
        self, provider: str, message: str, *, issues: list[ResponseIssue] | None = None
    ) -> None:
        super().__init__(provider, message)
        self.issues = issues or []
