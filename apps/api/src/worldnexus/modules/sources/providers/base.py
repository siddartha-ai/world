"""The provider contract: :class:`BaseProvider` (ADR-0019, ARCHITECTURE.md §5.1).

A provider is one external source. It implements two methods:

- ``fetch(window)`` calls the source through ``self.http``, validates the
  response against a Pydantic model of the source's documented format, and
  returns one :class:`RawRecord` per item, payload kept as published;
- ``normalize(record)`` maps one raw record to the domain format (for event
  sources, ``CanonicalEvent``) or raises.

Everything else (enablement and credential checks, health recording, logging,
per-record rejection) is done once, here, by :meth:`BaseProvider.collect`.
Storing raw records and normalized items is the ingestion engine's job; it
calls ``collect`` and never needs to know which provider it is talking to.
"""

import logging
from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, ClassVar, Final, Self, final

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    ValidationError,
    model_validator,
)

from worldnexus.modules.sources.providers.config import ProviderConfig, ProviderSettings
from worldnexus.modules.sources.providers.errors import (
    NormalizationError,
    ProviderDisabledError,
    ProviderError,
    ProviderNotConfiguredError,
    ProviderRateLimitedError,
    ResponseIssue,
)
from worldnexus.modules.sources.providers.health import HealthStore, HealthStoreUnavailableError
from worldnexus.modules.sources.providers.http import (
    ProviderHttpClient,
    response_issues,
    validate_payload,
)
from worldnexus.modules.sources.providers.metadata import ProviderMetadata

logger = logging.getLogger("worldnexus.providers")

_MAX_RECORDS_PER_BATCH: Final = 100_000


class FetchWindow(BaseModel):
    """The time range a fetch covers. Either end may be open."""

    model_config = ConfigDict(frozen=True)

    start: AwareDatetime | None = None
    end: AwareDatetime | None = None

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if self.start and self.end and self.end < self.start:
            raise ValueError("window end is before its start")
        return self


class RawRecord(BaseModel):
    """One item as the provider published it (stored in ``sources_source_record``)."""

    model_config = ConfigDict(frozen=True)

    external_id: str = Field(min_length=1, max_length=512)
    # Any: provider JSON, shape varies per source; validated by the provider's own model.
    payload: dict[str, Any] | list[Any]
    source_url: HttpUrl | None = None
    published_at: AwareDatetime | None = None
    source_updated_at: AwareDatetime | None = None


class RejectedRecord(BaseModel):
    """A raw record that could not be normalized. Quarantined, never repaired."""

    record: RawRecord
    issues: list[ResponseIssue]


class NormalizedRecord[OutT](BaseModel):
    record: RawRecord
    item: OutT


class ProviderResult[OutT](BaseModel):
    """Everything one ``collect`` call produced."""

    provider: str
    window: FetchWindow
    # The part of ``window`` the source's answer covered (see ``covers_from``).
    covered: FetchWindow
    fetched_at: AwareDatetime
    records: list[RawRecord]
    normalized: list[NormalizedRecord[OutT]]
    rejected: list[RejectedRecord]


@dataclass(slots=True)
class ProviderContext:
    """What a provider instance gets from the framework."""

    config: ProviderConfig
    http: ProviderHttpClient
    health: HealthStore
    now: Callable[[], datetime] = field(default=lambda: datetime.now(UTC))


class BaseProvider[OutT](ABC):
    """Base class for every external data provider.

    Subclasses set ``metadata`` and implement :meth:`fetch` and :meth:`normalize`.
    A provider that reads extra environment variables sets ``settings_model``
    to a :class:`ProviderSettings` subclass.
    """

    metadata: ClassVar[ProviderMetadata]
    settings_model: ClassVar[type[ProviderSettings]] = ProviderSettings

    def __init__(self, context: ProviderContext) -> None:
        self._context = context
        self._covered_from: datetime | None = None
        self.logger = logging.getLogger(f"worldnexus.providers.{self.metadata.slug}")

    @property
    def slug(self) -> str:
        return self.metadata.slug

    @property
    def config(self) -> ProviderConfig:
        return self._context.config

    @property
    def http(self) -> ProviderHttpClient:
        return self._context.http

    def now(self) -> datetime:
        """The framework's clock (UTC). Use it instead of ``datetime.now`` so tests can fix it."""
        return self._context.now()

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        await self._context.http.aclose()

    # -- what each provider implements ---------------------------------

    @abstractmethod
    async def fetch(self, window: FetchWindow) -> list[RawRecord]:
        """Call the source and return its items for ``window``, unmodified.

        Validate the response with :meth:`validate` (or ``self.http.get_model``)
        so a format change at the source fails loudly instead of producing bad data.
        """

    @abstractmethod
    def normalize(self, record: RawRecord) -> OutT:
        """Map one raw record to the domain format.

        A provider whose valid records do not all describe something (a
        forecast day without a hazard, a deleted item) declares ``OutT`` as
        ``X | None`` and returns ``None`` for those: the raw record is still
        stored, nothing is invented for it.

        Raise :class:`NormalizationError` (or let a Pydantic ``ValidationError``
        escape) when the record cannot be mapped without guessing.
        """

    # -- helpers for implementations -------------------------------------

    def validate[M: BaseModel](self, model: type[M], data: object) -> M:
        """Validate decoded response data; raises ``InvalidResponseError`` with issues."""
        return validate_payload(self.slug, model, data)

    def covers_from(self, moment: datetime) -> None:
        """Say from ``fetch`` how far back the source's answer reaches.

        Many sources offer a rolling period or a capped number of files. After a
        long gap they do not reach back to ``window.start``; the run then records
        only the covered part, so the rest shows as a gap, not as a quiet period.
        """
        self._covered_from = moment

    def _covered(self, window: FetchWindow) -> FetchWindow:
        reached = self._covered_from
        if reached is None or (window.start is not None and reached <= window.start):
            return window
        if window.end is not None:
            reached = min(reached, window.end)
        return FetchWindow(start=reached, end=window.end)

    # -- the framework's side --------------------------------------------

    def ensure_ready(self) -> None:
        """Raise unless the provider is enabled and has the credentials it requires."""
        if not self.config.enabled:
            raise ProviderDisabledError(
                self.slug, f"set {self.metadata.env_prefix}ENABLED=true to use this provider"
            )
        if self.metadata.auth.credentials_required and not self.config.has_credentials:
            raise ProviderNotConfiguredError(
                self.slug, f"set {self.metadata.env_prefix}API_KEY to use this provider"
            )

    @final
    async def collect(self, window: FetchWindow) -> ProviderResult[OutT]:
        """Fetch, validate and normalize one window, recording health and logging the outcome."""
        self.ensure_ready()
        fetched_at = self._context.now()
        self._covered_from = None
        try:
            records = await self.fetch(window)
        except ProviderRateLimitedError as exc:
            if not exc.local_budget:
                wait = exc.retry_after_seconds or self.config.backoff_base_seconds
                until = datetime.fromtimestamp(fetched_at.timestamp() + wait, tz=UTC)
                await self._record(
                    self._context.health.record_rate_limited(self.slug, fetched_at, until)
                )
            self._log_failure(exc)
            raise
        except ProviderError as exc:
            if exc.counts_as_failure:
                await self._record(
                    self._context.health.record_failure(
                        self.slug, fetched_at, exc.code, exc.message
                    )
                )
            self._log_failure(exc)
            raise
        except Exception as exc:
            # A bug in the provider, not in the source. Still a failed fetch.
            message = f"unexpected {type(exc).__name__} in provider code"
            await self._record(
                self._context.health.record_failure(self.slug, fetched_at, "provider_bug", message)
            )
            self.logger.exception(
                "provider fetch crashed", extra={"fields": {"provider": self.slug}}
            )
            raise

        if len(records) > _MAX_RECORDS_PER_BATCH:
            # Treat as a malformed response rather than loading an unbounded batch.
            message = f"{len(records)} records exceed the {_MAX_RECORDS_PER_BATCH} batch limit"
            await self._record(
                self._context.health.record_failure(
                    self.slug, fetched_at, "invalid_response", message
                )
            )
            raise ProviderError(self.slug, message)

        await self._record(self._context.health.record_success(self.slug, fetched_at))
        normalized, rejected = self._normalize_all(records)
        self.logger.info(
            "provider collect finished",
            extra={
                "fields": {
                    "provider": self.slug,
                    "records": len(records),
                    "normalized": len(normalized),
                    "rejected": len(rejected),
                }
            },
        )
        return ProviderResult[OutT](
            provider=self.slug,
            window=window,
            covered=self._covered(window),
            fetched_at=fetched_at,
            records=records,
            normalized=normalized,
            rejected=rejected,
        )

    def _normalize_all(
        self, records: list[RawRecord]
    ) -> tuple[list[NormalizedRecord[OutT]], list[RejectedRecord]]:
        normalized: list[NormalizedRecord[OutT]] = []
        rejected: list[RejectedRecord] = []
        seen: set[str] = set()
        for record in records:
            if record.external_id in seen:
                issue = ResponseIssue(
                    field="external_id",
                    code="duplicate_external_id",
                    message="the response lists this external id more than once",
                )
                rejected.append(RejectedRecord(record=record, issues=[issue]))
                continue
            seen.add(record.external_id)
            try:
                item = self.normalize(record)
            except NormalizationError as exc:
                issues = exc.issues or [
                    ResponseIssue(field="<record>", code=exc.code, message=exc.message)
                ]
                rejected.append(RejectedRecord(record=record, issues=issues))
            except ValidationError as exc:
                rejected.append(RejectedRecord(record=record, issues=response_issues(exc)))
            else:
                normalized.append(NormalizedRecord[OutT](record=record, item=item))
        return normalized, rejected

    async def _record(self, write: Awaitable[None]) -> None:
        """Health is best effort: a Redis outage must not fail the fetch itself."""
        try:
            await write
        except HealthStoreUnavailableError as exc:
            self.logger.warning(
                "provider health not recorded",
                extra={"fields": {"provider": self.slug, "error_type": str(exc)}},
            )

    def _log_failure(self, exc: ProviderError) -> None:
        self.logger.warning(
            "provider collect failed",
            extra={"fields": {"provider": self.slug, "error_code": exc.code, "error": exc.message}},
        )
