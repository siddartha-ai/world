"""Reading stored headlines (ADR-0044). No HTTP types, no SQL."""

import base64
import binascii
import uuid
from datetime import UTC, datetime, timedelta
from typing import Final

from sqlalchemy.ext.asyncio import AsyncSession

from worldnexus.core.errors import AppError
from worldnexus.modules.geo import country_name
from worldnexus.modules.news.ingestion import news_providers
from worldnexus.modules.news.models import Article
from worldnexus.modules.news.repository import ArticleRepository, NewsQuery
from worldnexus.modules.news.schemas import (
    ArticleTopic,
    CountryMention,
    NewsBucket,
    NewsCountryCount,
    NewsPage,
    NewsPageInfo,
    NewsSourceOut,
    NewsStats,
    StoryOut,
)
from worldnexus.modules.sources import source_summaries

MAX_PAGE_SIZE: Final = 100
TOP_COUNTRIES: Final = 10
MAX_WINDOW: Final = timedelta(days=366)
_BUCKETS: Final = tuple(timedelta(minutes=m) for m in (15, 60, 180, 720, 1440, 10_080))
_TARGET_BUCKETS: Final = 60


class InvalidNewsCursorError(AppError):
    status_code = 400
    title = "Invalid cursor"
    code = "invalid_cursor"


class InvalidNewsWindowError(AppError):
    status_code = 422
    title = "Invalid filter"
    code = "invalid_filter"


def _encode(article: Article) -> str:
    raw = f"{article.seen_at.isoformat()}|{article.id}".encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _decode(value: str) -> tuple[datetime, uuid.UUID]:
    try:
        raw = base64.urlsafe_b64decode(value + "=" * (-len(value) % 4)).decode()
        seen_at, article_id = raw.split("|")
        moment = datetime.fromisoformat(seen_at)
        if moment.tzinfo is None:
            raise ValueError("naive")
        return moment, uuid.UUID(article_id)
    except (ValueError, binascii.Error) as exc:
        raise InvalidNewsCursorError(
            detail="The cursor is malformed; start again without it."
        ) from exc


def _story(article: Article, copies: int) -> StoryOut:
    return StoryOut(
        id=str(article.id),
        title=article.title,
        url=article.url,
        outlet=article.outlet,
        seen_at=article.seen_at,
        published_at=article.published_at,
        topics=[ArticleTopic.model_validate(match) for match in article.matches],
        countries=[CountryMention(code=c, name=country_name(c)) for c in article.country_codes],
        article_count=copies,
    )


async def list_stories(
    session: AsyncSession, query: NewsQuery, *, cursor: str | None = None, limit: int = 20
) -> NewsPage:
    """Headlines matching the filters, newest first, each listed once."""
    _check_window(query.start, query.end)
    after = _decode(cursor) if cursor else None
    rows = await ArticleRepository(session).stories(query, after=after, limit=limit + 1)
    shown = rows[:limit]
    slugs = [p.metadata.slug for p in news_providers()] if shown else []
    summaries = await source_summaries(session, slugs) if slugs else []
    return NewsPage(
        items=[_story(article, copies) for article, copies in shown],
        page=NewsPageInfo(
            next_cursor=_encode(shown[-1][0]) if len(rows) > limit else None, limit=limit
        ),
        sources=[
            NewsSourceOut(
                slug=s.slug,
                name=s.name,
                license=s.license,
                attribution=s.attribution,
                homepage_url=s.homepage_url,
                terms_url=s.terms_url,
            )
            for s in summaries
        ],
    )


async def news_stats(
    session: AsyncSession, query: NewsQuery, *, now: datetime | None = None
) -> NewsStats:
    """Counts for a period (default: the last 24 hours)."""
    end = query.end or now or datetime.now(UTC)
    start = query.start or end - timedelta(days=1)
    _check_window(start, end)
    if end - start > MAX_WINDOW:
        raise InvalidNewsWindowError(detail="The period may be at most 366 days.")
    step = next((s for s in _BUCKETS if (end - start) / s <= _TARGET_BUCKETS), _BUCKETS[-1])
    query = NewsQuery(
        topic=query.topic, country=query.country, text=query.text, start=start, end=end
    )
    repository = ArticleRepository(session)
    counts = await repository.counts(query)
    by_bucket = await repository.histogram(query, origin=start, step=step)
    buckets = []
    moment = start
    while moment < end:
        buckets.append(NewsBucket(start=moment, stories=by_bucket.get(moment, 0)))
        moment += step
    return NewsStats(
        start=start,
        end=end,
        stories=counts.stories,
        articles=counts.articles,
        outlets=counts.outlets,
        countries=[
            NewsCountryCount(code=code, name=country_name(code), stories=n)
            for code, n in await repository.top_countries(query, limit=TOP_COUNTRIES)
        ],
        bucket_seconds=int(step.total_seconds()),
        buckets=buckets,
        latest_seen_at=await repository.latest_seen_at(),
    )


def _check_window(start: datetime | None, end: datetime | None) -> None:
    if start is not None and end is not None and end <= start:
        raise InvalidNewsWindowError(detail="end must be after start.")
