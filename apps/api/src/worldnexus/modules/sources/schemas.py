"""Sources module DTOs: the provider status API (ADR-0019)."""

from datetime import datetime

from pydantic import BaseModel, Field, HttpUrl

from worldnexus.modules.sources.providers.health import HealthStatus
from worldnexus.modules.sources.providers.metadata import (
    AccessModel,
    AuthKind,
    ProviderDomain,
    RateWindow,
)


class AttributionOut(BaseModel):
    text: str = Field(description="Show this wherever the provider's data is displayed")
    url: HttpUrl | None
    license: str
    license_url: HttpUrl | None


class AccessOut(BaseModel):
    model: AccessModel = Field(description="open, free_with_key, freemium or paid")
    rate_limits: list[RateWindow] = Field(
        description="Request budget in force: at most `requests` per `period_seconds`"
    )
    notes: str | None
    pricing_url: HttpUrl | None


class AuthOut(BaseModel):
    kind: AuthKind
    required: bool
    credentials_configured: bool = Field(
        description="Whether a credential is set in the environment. The value is never exposed."
    )


class HealthOut(BaseModel):
    status: HealthStatus
    last_attempt_at: datetime | None
    last_success_at: datetime | None
    last_failure_at: datetime | None
    consecutive_failures: int
    last_error_code: str | None
    last_error_message: str | None
    rate_limited_until: datetime | None


class ProviderStatus(BaseModel):
    """A provider's metadata, terms, configuration state and observed health."""

    slug: str
    name: str
    description: str
    domain: ProviderDomain
    publisher: str
    homepage_url: HttpUrl
    documentation_url: HttpUrl
    terms_url: HttpUrl
    review_doc: str = Field(description="This repository's review of the source's terms")
    attribution: AttributionOut
    access: AccessOut
    auth: AuthOut
    enabled: bool
    config_errors: list[str] = Field(
        description="Environment variables that are set but invalid (names only)"
    )
    health: HealthOut
