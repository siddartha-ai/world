"""News routes (ADR-0043). HTTP concerns only."""

from typing import Annotated, Final

from fastapi import APIRouter, Query, Response
from pydantic import AwareDatetime

from worldnexus.api.dependencies import DbSessionDep
from worldnexus.api.responses import ApiResponse, envelope
from worldnexus.modules.news import service
from worldnexus.modules.news.repository import NewsQuery
from worldnexus.modules.news.schemas import NewsPage, NewsStats
from worldnexus.modules.news.topics import Topic

router = APIRouter(prefix="/headlines", tags=["headlines"])

_SHORT_CACHE: Final = "private, max-age=30"

TopicQuery = Annotated[Topic | None, Query(description="Only headlines listed under this topic")]
Country = Annotated[
    str | None,
    Query(pattern=r"^[A-Za-z]{2}$", description="ISO 3166-1 alpha-2 code the article mentions"),
]
Text = Annotated[
    str | None, Query(min_length=2, max_length=200, description="Words in the headline")
]
Start = Annotated[
    AwareDatetime | None, Query(description="Read by the source at or after (ISO 8601 with offset)")
]
End = Annotated[AwareDatetime | None, Query(description="Read by the source before")]


def _query(
    topic: Topic | None,
    country: str | None,
    q: str | None,
    start: AwareDatetime | None,
    end: AwareDatetime | None,
) -> NewsQuery:
    return NewsQuery(
        topic=topic.value if topic else None,
        country=country.upper() if country else None,
        text=(q.strip() or None) if q else None,
        start=start,
        end=end,
    )


@router.get("", summary="List news headlines")
async def list_news(
    session: DbSessionDep,
    response: Response,
    topic: TopicQuery = None,
    country: Country = None,
    q: Text = None,
    start: Start = None,
    end: End = None,
    cursor: Annotated[str | None, Query(max_length=200)] = None,
    limit: Annotated[int, Query(ge=1, le=service.MAX_PAGE_SIZE)] = 20,
) -> ApiResponse[NewsPage]:
    """Headlines of news articles, newest first, with a link to each outlet's page.
    Copies of one headline are listed once with their number. Headlines are what
    outlets wrote; WorldNexus has not checked them."""
    response.headers["Cache-Control"] = _SHORT_CACHE
    query = _query(topic, country, q, start, end)
    return envelope(await service.list_stories(session, query, cursor=cursor, limit=limit))


@router.get("/stats", summary="Count news headlines")
async def news_stats(
    session: DbSessionDep,
    response: Response,
    topic: TopicQuery = None,
    country: Country = None,
    q: Text = None,
    start: Start = None,
    end: End = None,
) -> ApiResponse[NewsStats]:
    """Headlines, outlets, the countries mentioned most and headlines over time for a
    period (default: the last 24 hours). Coverage volume, not a measure of events."""
    response.headers["Cache-Control"] = _SHORT_CACHE
    return envelope(await service.news_stats(session, _query(topic, country, q, start, end)))
