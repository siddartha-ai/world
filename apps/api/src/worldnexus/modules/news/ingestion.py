"""Ingestion of news providers (ADR-0044): fetch, keep new headlines, drop old ones.

Simpler than the event pipeline (ADR-0020), whose bookkeeping it shares: articles
need no enrichment, deduplication or raw copy, because the row *is* what the
source published. A run records no fetch window: headlines are not events, so
reading them must not count as event coverage (ADR-0033).
"""

import logging
import time
import uuid
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, Final

import httpx2
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from worldnexus.core.redis import create_redis_client
from worldnexus.core.settings import Settings
from worldnexus.db.engine import create_async_db_engine
from worldnexus.db.session import create_async_session_factory
from worldnexus.modules.news.repository import ArticleRepository
from worldnexus.modules.news.schemas import ArticleDraft
from worldnexus.modules.sources import (
    BaseProvider,
    FetchWindow,
    ProviderError,
    ProviderRegistry,
    RateLimiter,
    RedisHealthStore,
    RedisRateLimitBackend,
    build_provider,
    finish_ingestion_run,
    get_provider_registry,
    start_ingestion_run,
    sync_source,
)

logger = logging.getLogger("worldnexus.ingestion")

NewsProvider = type[BaseProvider[ArticleDraft]]

LOCK_PREFIX: Final = "worldnexus:ingest:lock:"
LOCK_TIMEOUT_SECONDS: Final = 30 * 60
DEFAULT_RETENTION_DAYS: Final = 30
_CONNECTOR_PACKAGE: Final = "worldnexus.modules.news.connectors."


@dataclass(slots=True)
class NewsReport:
    """What one ingestion of one news provider did."""

    provider: str
    status: str  # succeeded | partial | failed | skipped
    reason: str | None = None
    run_id: uuid.UUID | None = None
    records_fetched: int = 0
    articles_created: int = 0
    articles_unchanged: int = 0
    articles_deleted: int = 0  # past the retention period
    records_quarantined: int = 0  # rejected; not stored
    duration_ms: int = 0
    issues: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["run_id"] = str(self.run_id) if self.run_id else None
        return data


def news_providers(registry: ProviderRegistry | None = None) -> list[NewsProvider]:
    """Registered providers that feed headlines (those in ``news/connectors``)."""
    providers = registry if registry is not None else get_provider_registry()
    return [p for p in providers if p.__module__.startswith(_CONNECTOR_PACKAGE)]


def news_provider(slug: str, registry: ProviderRegistry | None = None) -> NewsProvider:
    for provider in news_providers(registry):
        if provider.metadata.slug == slug:
            return provider
    msg = f"no news provider is registered as {slug!r}"
    raise LookupError(msg)


async def ingest_news(
    provider: NewsProvider,
    *,
    settings: Settings,
    session_factory: async_sessionmaker[AsyncSession],
    redis: Redis,
    task_id: str | None = None,
    transport: httpx2.AsyncBaseTransport | None = None,
    now: Callable[[], datetime] | None = None,
) -> NewsReport:
    """Ingest one news provider once. Provider failures are reported, not raised."""
    slug = provider.metadata.slug
    clock = now or (lambda: datetime.now(UTC))
    instance = build_provider(
        provider,
        settings=settings,
        limiter=RateLimiter(RedisRateLimitBackend(redis)),
        health=RedisHealthStore(redis),
        transport=transport,
        now=clock,
    )
    async with instance:
        try:
            instance.ensure_ready()
        except ProviderError as exc:
            return NewsReport(provider=slug, status="skipped", reason=exc.message)
        lock = redis.lock(LOCK_PREFIX + slug, timeout=LOCK_TIMEOUT_SECONDS, blocking=False)
        if not await lock.acquire():
            return NewsReport(
                provider=slug, status="skipped", reason="another ingestion of it is running"
            )
        try:
            report = await _run(instance, session_factory, clock, task_id)
        finally:
            try:
                await lock.release()
            except RedisError:  # expired or Redis gone; the TTL cleans up
                logger.warning("ingestion lock not released", extra={"fields": {"provider": slug}})
    logger.info("news ingestion finished", extra={"fields": report.as_dict()})
    return report


async def _run(
    provider: BaseProvider[ArticleDraft],
    session_factory: async_sessionmaker[AsyncSession],
    clock: Callable[[], datetime],
    task_id: str | None,
) -> NewsReport:
    started = time.perf_counter()
    async with session_factory() as session:
        source_id = await sync_source(session, type(provider), provider.config)
        window = FetchWindow(
            start=await ArticleRepository(session).latest_seen_at(source_id), end=clock()
        )
        run_id = await start_ingestion_run(session, source_id, FetchWindow(), task_id=task_id)
        await session.commit()

    report = NewsReport(provider=provider.slug, status="running", run_id=run_id)
    drafts: list[ArticleDraft] = []
    error: str | None = None
    try:
        result = await provider.collect(window)
    except ProviderError as exc:
        error = f"{exc.code}: {exc.message}"
    except Exception as exc:  # a bug in provider code: record it, keep others going
        logger.exception("provider crashed", extra={"fields": {"provider": provider.slug}})
        error = f"provider_bug: unexpected {type(exc).__name__}"
    else:
        drafts = [item.item for item in result.normalized]
        report.records_fetched = len(result.records)
        report.records_quarantined = len(result.rejected)
        report.issues = [
            f"{r.record.external_id}: {r.issues[0].field} {r.issues[0].code}"
            for r in result.rejected[:20]
            if r.issues
        ]

    async with session_factory() as session:
        if error is None:
            articles = ArticleRepository(session)
            report.articles_created = await articles.add_new(source_id, drafts)
            report.articles_unchanged = len(drafts) - report.articles_created
            days = getattr(provider.config.settings, "retention_days", DEFAULT_RETENTION_DAYS)
            report.articles_deleted = await articles.delete_older_than(
                source_id, clock() - timedelta(days=days)
            )
        report.duration_ms = round((time.perf_counter() - started) * 1000)
        report.status = await finish_ingestion_run(
            session,
            run_id,
            fetched=report.records_fetched,
            created=report.articles_created,
            updated=0,
            quarantined=report.records_quarantined,
            stats={
                "articles_unchanged": report.articles_unchanged,
                "articles_deleted": report.articles_deleted,
                "duration_ms": report.duration_ms,
            },
            error_message=error[:1_000] if error else None,
        )
        await session.commit()
    report.reason = error
    return report


async def run_news_ingestion(
    providers: Sequence[NewsProvider], *, settings: Settings, task_id: str | None = None
) -> list[NewsReport]:
    """Ingest ``providers`` one after another with resources built from ``settings``."""
    engine = create_async_db_engine(settings)
    redis = create_redis_client(settings)
    session_factory = create_async_session_factory(engine)
    try:
        return [
            await ingest_news(
                provider,
                settings=settings,
                session_factory=session_factory,
                redis=redis,
                task_id=task_id,
            )
            for provider in providers
        ]
    finally:
        await redis.aclose()
        await engine.dispose()
