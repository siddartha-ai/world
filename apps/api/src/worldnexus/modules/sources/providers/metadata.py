"""What a provider declares about itself: identity, terms, access and limits.

Every provider class carries one :class:`ProviderMetadata`. It is validated
when the provider is registered, served by the provider status endpoint and
mirrors the provider's ``docs/data-sources/<slug>.md`` review (ADR-0010).
"""

import re
from enum import StrEnum
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator

SLUG_PATTERN = r"^[a-z0-9][a-z0-9_-]{0,63}$"
# A host name as it appears in a URL, lower case, no scheme, port or path.
_HOST_PATTERN = (
    r"^(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)(\.[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)*$"
)


class ProviderDomain(StrEnum):
    """The module whose data the provider feeds (CLAUDE.md §3)."""

    EVENTS = "events"
    NEWS = "news"
    WEATHER = "weather"
    MARKETS = "markets"
    CYBER = "cyber"
    GEO = "geo"


class ProviderKind(StrEnum):
    """How the source publishes: mirrors ``sources_source.kind``."""

    API = "api"  # query API
    FEED = "feed"  # a polled document (GeoJSON, RSS, Atom)
    DATASET = "dataset"  # bulk files


class SourceType(StrEnum):
    """What kind of source the provider is, for evidence labels (ADR-0027).

    It says who speaks, not whether the content is true: no type makes a
    record verified.
    """

    PRIMARY = "primary"  # publishes its own observations or measurements (a seismic network)
    OFFICIAL = "official"  # a government or institutional body speaking for itself
    NEWS = "news"  # a news outlet reporting what others observed or said
    AGGREGATOR = "aggregator"  # indexes or codes other outlets' reporting (GDELT)
    UNKNOWN = "unknown"  # not reviewed: its records are labelled unverified reports


class AuthKind(StrEnum):
    NONE = "none"
    API_KEY_HEADER = "api_key_header"  # key sent in a named request header
    API_KEY_QUERY = "api_key_query"  # key sent as a named query parameter
    BEARER = "bearer"  # Authorization: Bearer <key>


class AccessModel(StrEnum):
    """How the provider grants access. Nothing is assumed to be free and unlimited."""

    OPEN = "open"  # no account needed; fair-use limits still apply
    FREE_WITH_KEY = "free_with_key"  # free account or key required
    FREEMIUM = "freemium"  # free tier with quotas; paid plans lift them
    PAID = "paid"  # no usable free tier


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class AuthSpec(_Frozen):
    """How credentials are sent. The credential itself only ever comes from the environment."""

    kind: AuthKind = AuthKind.NONE
    # Header or query parameter name for the API-key kinds, e.g. "X-Api-Key".
    name: str | None = Field(default=None, min_length=1, max_length=100)
    # False: the provider works without a key but a key raises limits.
    required: bool = True

    @model_validator(mode="after")
    def _name_matches_kind(self) -> Self:
        needs_name = self.kind in {AuthKind.API_KEY_HEADER, AuthKind.API_KEY_QUERY}
        if needs_name and self.name is None:
            msg = f"auth kind {self.kind.value!r} needs the header or parameter name"
            raise ValueError(msg)
        if not needs_name and self.name is not None:
            msg = f"auth kind {self.kind.value!r} takes no name"
            raise ValueError(msg)
        return self

    @property
    def uses_credentials(self) -> bool:
        return self.kind is not AuthKind.NONE

    @property
    def credentials_required(self) -> bool:
        return self.uses_credentials and self.required


class RateWindow(_Frozen):
    """At most ``requests`` requests in any fixed window of ``period_seconds``."""

    requests: int = Field(gt=0)
    period_seconds: int = Field(gt=0, le=31 * 24 * 3600)

    def __str__(self) -> str:
        return f"{self.requests}/{self.period_seconds}"


class AccessPolicy(_Frozen):
    """Access terms as documented by the provider, recorded at review time."""

    model: AccessModel
    # Client-side request budget. Every attempt, retries included, counts.
    # Use the free tier's documented limits; operators on a paid plan may
    # raise them with PROVIDER_<SLUG>_RATE_LIMITS.
    rate_limits: tuple[RateWindow, ...] = Field(min_length=1)
    notes: str | None = Field(
        default=None,
        max_length=1000,
        description="Quotas, plan limits or fair-use expectations in the provider's words",
    )
    pricing_url: HttpUrl | None = None

    @model_validator(mode="after")
    def _distinct_periods(self) -> Self:
        periods = [window.period_seconds for window in self.rate_limits]
        if len(periods) != len(set(periods)):
            raise ValueError("rate_limits must not repeat a period")
        return self


class Attribution(_Frozen):
    """What the provider asks us to display wherever its data is shown."""

    text: str = Field(min_length=1, max_length=500)
    url: HttpUrl | None = None
    license: str = Field(min_length=1, max_length=200, description="License name, e.g. CC BY 4.0")
    license_url: HttpUrl | None = None


class ProviderMetadata(_Frozen):
    """Static facts about a provider. Reviewed before the provider merges (CLAUDE.md §2.7)."""

    slug: str = Field(pattern=SLUG_PATTERN)
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=1000)
    domain: ProviderDomain
    publisher: str = Field(min_length=1, max_length=200)
    homepage_url: HttpUrl
    documentation_url: HttpUrl = Field(description="The provider's API documentation")
    terms_url: HttpUrl = Field(description="The provider's terms of use")
    attribution: Attribution
    access: AccessPolicy
    auth: AuthSpec = AuthSpec()
    # Outbound requests may only reach these hosts over HTTPS (SSRF allowlist).
    allowed_hosts: frozenset[str] = Field(min_length=1)
    # The repository's review of this source, e.g. "docs/data-sources/usgs.md".
    review_doc: str = Field(pattern=r"^docs/data-sources/[a-z0-9_-]+\.md$")
    kind: ProviderKind = ProviderKind.API
    # Reviewed with the source's terms; "unknown" until someone decides (ADR-0027).
    source_type: SourceType = SourceType.UNKNOWN
    # How often scheduled ingestion polls this provider; None: never scheduled.
    # Operators may override it with PROVIDER_<SLUG>_POLL_INTERVAL_SECONDS.
    poll_interval_seconds: int | None = Field(default=None, ge=60, le=7 * 86_400)

    @model_validator(mode="after")
    def _hosts_are_plain_names(self) -> Self:
        for host in self.allowed_hosts:
            if not re.fullmatch(_HOST_PATTERN, host):
                msg = f"allowed host must be a lower-case host name, got {host!r}"
                raise ValueError(msg)
        return self

    @property
    def env_prefix(self) -> str:
        """Prefix of this provider's environment variables, e.g. ``PROVIDER_USGS_``."""
        return provider_env_prefix(self.slug)


def provider_env_prefix(slug: str) -> str:
    return f"PROVIDER_{slug.upper().replace('-', '_')}_"
