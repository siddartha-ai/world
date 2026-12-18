"""sources module: the source registry, raw provider records and the provider framework.

Public interface for other modules (CLAUDE.md §3): import only what is listed here.
Provider implementations (``<module>/connectors/<source>.py``) import the
framework names below; see docs/providers.md.
"""

from worldnexus.modules.sources.providers.base import (
    BaseProvider,
    FetchWindow,
    NormalizedRecord,
    ProviderContext,
    ProviderResult,
    RawRecord,
    RejectedRecord,
)
from worldnexus.modules.sources.providers.config import ProviderConfig, ProviderSettings
from worldnexus.modules.sources.providers.errors import (
    HostNotAllowedError,
    InvalidResponseError,
    NormalizationError,
    ProviderAuthError,
    ProviderConnectionError,
    ProviderDisabledError,
    ProviderError,
    ProviderHTTPError,
    ProviderNotConfiguredError,
    ProviderRateLimitedError,
    ProviderTimeoutError,
    ResponseIssue,
    ResponseTooLargeError,
)
from worldnexus.modules.sources.providers.factory import build_provider, load_provider_config
from worldnexus.modules.sources.providers.health import (
    HealthStatus,
    HealthStore,
    InMemoryHealthStore,
    RedisHealthStore,
)
from worldnexus.modules.sources.providers.metadata import (
    AccessModel,
    AccessPolicy,
    Attribution,
    AuthKind,
    AuthSpec,
    ProviderDomain,
    ProviderMetadata,
    RateWindow,
)
from worldnexus.modules.sources.providers.ratelimit import (
    InMemoryRateLimitBackend,
    RateLimiter,
    RedisRateLimitBackend,
)
from worldnexus.modules.sources.providers.registry import (
    ENTRY_POINT_GROUP,
    ProviderRegistrationError,
    ProviderRegistry,
    UnknownProviderError,
    get_provider_registry,
)
from worldnexus.modules.sources.service import (
    RecordKey,
    record_keys_for_ids,
    resolve_valid_record_ids,
)

__all__ = [
    "ENTRY_POINT_GROUP",
    "AccessModel",
    "AccessPolicy",
    "Attribution",
    "AuthKind",
    "AuthSpec",
    "BaseProvider",
    "FetchWindow",
    "HealthStatus",
    "HealthStore",
    "HostNotAllowedError",
    "InMemoryHealthStore",
    "InMemoryRateLimitBackend",
    "InvalidResponseError",
    "NormalizationError",
    "NormalizedRecord",
    "ProviderAuthError",
    "ProviderConfig",
    "ProviderConnectionError",
    "ProviderContext",
    "ProviderDisabledError",
    "ProviderDomain",
    "ProviderError",
    "ProviderHTTPError",
    "ProviderMetadata",
    "ProviderNotConfiguredError",
    "ProviderRateLimitedError",
    "ProviderRegistrationError",
    "ProviderRegistry",
    "ProviderResult",
    "ProviderSettings",
    "ProviderTimeoutError",
    "RateLimiter",
    "RateWindow",
    "RawRecord",
    "RecordKey",
    "RedisHealthStore",
    "RedisRateLimitBackend",
    "RejectedRecord",
    "ResponseIssue",
    "ResponseTooLargeError",
    "UnknownProviderError",
    "build_provider",
    "get_provider_registry",
    "load_provider_config",
    "record_keys_for_ids",
    "resolve_valid_record_ids",
]
