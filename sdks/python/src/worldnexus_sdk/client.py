"""The WorldNexus client: ``WorldNexus(...).events.search(...)`` and friends."""

import builtins
import time
import uuid
from collections.abc import Callable, Iterator, Sequence
from datetime import datetime
from types import TracebackType
from typing import Any, Literal, Self

import httpx2
from pydantic import TypeAdapter

from worldnexus_sdk._http import HttpCore, QueryValue
from worldnexus_sdk.models import (
    Country,
    Earthquake,
    Event,
    EventDetail,
    Liveness,
    Page,
    Provider,
    Readiness,
    SeverityLevel,
    Status,
    WeatherEvent,
)

Sort = Literal["newest", "oldest"]
BBox = tuple[float, float, float, float]
MAX_PAGE_SIZE = 200


def _iso(value: datetime | None, name: str) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None or value.utcoffset() is None:
        msg = f"{name} must be timezone-aware (for example datetime.now(UTC))"
        raise ValueError(msg)
    return value.isoformat()


def _bbox(value: BBox | None) -> str | None:
    if value is None:
        return None
    min_lon, min_lat, max_lon, max_lat = value
    return f"{min_lon},{min_lat},{max_lon},{max_lat}"


def _countries(values: Sequence[str] | None) -> list[str] | None:
    return [v.upper() for v in values] if values else None


def _event_id(value: str | uuid.UUID) -> str:
    try:
        return str(uuid.UUID(str(value)))
    except ValueError as exc:
        msg = f"event id must be a UUID, got {value!r}"
        raise ValueError(msg) from exc


def _filters(
    *,
    query: str | None,
    categories: Sequence[str] | None,
    countries: Sequence[str] | None,
    severities: Sequence[SeverityLevel] | None,
    sources: Sequence[str] | None,
    since: datetime | None,
    until: datetime | None,
    bbox: BBox | None,
    sort: Sort,
    limit: int,
    cursor: str | None,
) -> dict[str, QueryValue | None]:
    if not 1 <= limit <= MAX_PAGE_SIZE:
        msg = f"limit must be between 1 and {MAX_PAGE_SIZE}"
        raise ValueError(msg)
    return {
        "q": query,
        "category": list(categories) if categories else None,
        "country": _countries(countries),
        "severity": list(severities) if severities else None,
        "source": list(sources) if sources else None,
        "start": _iso(since, "since"),
        "end": _iso(until, "until"),
        "bbox": _bbox(bbox),
        "sort": sort,
        "limit": limit,
        "cursor": cursor,
    }


class _Resource:
    def __init__(self, core: HttpCore) -> None:
        self._core = core

    def _page[T](self, adapter: TypeAdapter[Page[T]], path: str, params: dict[str, Any]) -> Page[T]:
        envelope = self._core.get(path, params)
        # Any: the page document as JSON.
        data: dict[str, Any] = envelope.data if isinstance(envelope.data, dict) else {}
        raw_page = data.get("page")
        page_info: dict[str, Any] = raw_page if isinstance(raw_page, dict) else {}
        return adapter.validate_python(
            {
                "items": data.get("items", []),
                "next_cursor": page_info.get("next_cursor"),
                "limit": page_info.get("limit", params.get("limit")),
                "sources": data.get("sources", []),
                "request_id": envelope.request_id,
            }
        )

    @staticmethod
    def _iterate[T](fetch: Callable[[str | None], Page[T]], max_items: int | None) -> Iterator[T]:
        if max_items is not None and max_items < 0:
            raise ValueError("max_items must not be negative")
        cursor: str | None = None
        yielded = 0
        while True:
            page = fetch(cursor)
            for item in page.items:
                if max_items is not None and yielded >= max_items:
                    return
                yield item
                yielded += 1
            if page.next_cursor is None or not page.items:
                return
            cursor = page.next_cursor


_EVENT_PAGE = TypeAdapter(Page[Event])
_EARTHQUAKE_PAGE = TypeAdapter(Page[Earthquake])
_WEATHER_PAGE = TypeAdapter(Page[WeatherEvent])


class Events(_Resource):
    def search(
        self,
        query: str | None = None,
        *,
        categories: Sequence[str] | None = None,
        countries: Sequence[str] | None = None,
        severities: Sequence[SeverityLevel] | None = None,
        sources: Sequence[str] | None = None,
        since: datetime | None = None,
        until: datetime | None = None,
        bbox: BBox | None = None,
        sort: Sort = "newest",
        limit: int = 50,
        cursor: str | None = None,
    ) -> Page[Event]:
        """One page of events (``GET /events``). Filters combine; values within one
        filter are alternatives. ``since`` and ``until`` must be timezone-aware."""
        params = _filters(
            query=query, categories=categories, countries=countries, severities=severities,
            sources=sources, since=since, until=until, bbox=bbox, sort=sort, limit=limit,
            cursor=cursor,
        )  # fmt: skip
        return self._page(_EVENT_PAGE, "/events", params)

    def iter(
        self,
        query: str | None = None,
        *,
        max_items: int | None = None,
        page_size: int = 100,
        **filters: Any,  # Any: the keyword filters of search()
    ) -> Iterator[Event]:
        """Every matching event, following cursors page by page (up to ``max_items``)."""
        return self._iterate(
            lambda cursor: self.search(query, limit=page_size, cursor=cursor, **filters),
            max_items,
        )

    def get(self, event_id: str | uuid.UUID) -> EventDetail:
        """One event with locations, evidence and source records (``GET /events/{id}``)."""
        envelope = self._core.get(f"/events/{_event_id(event_id)}")
        return EventDetail.model_validate(envelope.data)


class Earthquakes(_Resource):
    def list(
        self,
        *,
        min_magnitude: float | None = None,
        countries: Sequence[str] | None = None,
        since: datetime | None = None,
        until: datetime | None = None,
        bbox: BBox | None = None,
        sort: Sort = "newest",
        limit: int = 50,
        cursor: str | None = None,
    ) -> Page[Earthquake]:
        """One page of earthquakes with magnitude, depth and alerts (``GET /earthquakes``)."""
        params = _filters(
            query=None, categories=None, countries=countries, severities=None, sources=None,
            since=since, until=until, bbox=bbox, sort=sort, limit=limit, cursor=cursor,
        )  # fmt: skip
        params["min_magnitude"] = min_magnitude
        return self._page(_EARTHQUAKE_PAGE, "/earthquakes", params)

    def iter(
        self,
        *,
        max_items: int | None = None,
        page_size: int = 100,
        **filters: Any,  # Any: the keyword filters of list()
    ) -> Iterator[Earthquake]:
        """Every matching earthquake, following cursors (up to ``max_items``)."""
        return self._iterate(
            lambda cursor: self.list(limit=page_size, cursor=cursor, **filters), max_items
        )


class Weather(_Resource):
    def list(
        self,
        place: str | None = None,
        *,
        countries: Sequence[str] | None = None,
        since: datetime | None = None,
        until: datetime | None = None,
        bbox: BBox | None = None,
        sort: Sort = "newest",
        limit: int = 50,
        cursor: str | None = None,
    ) -> Page[WeatherEvent]:
        """One page of severe-weather events (``GET /weather``). Items with
        ``weather.forecast`` set are model forecasts, not official warnings."""
        params = _filters(
            query=place, categories=None, countries=countries, severities=None, sources=None,
            since=since, until=until, bbox=bbox, sort=sort, limit=limit, cursor=cursor,
        )  # fmt: skip
        return self._page(_WEATHER_PAGE, "/weather", params)

    def iter(
        self,
        place: str | None = None,
        *,
        max_items: int | None = None,
        page_size: int = 100,
        **filters: Any,  # Any: the keyword filters of list()
    ) -> Iterator[WeatherEvent]:
        """Every matching weather event, following cursors (up to ``max_items``)."""
        return self._iterate(
            lambda cursor: self.list(place, limit=page_size, cursor=cursor, **filters),
            max_items,
        )


_COUNTRIES = TypeAdapter(list[Country])
_PROVIDERS = TypeAdapter(list[Provider])


class Countries(_Resource):
    def list(self) -> builtins.list[Country]:
        """Every ISO 3166-1 country WorldNexus knows (``GET /countries``)."""
        return _COUNTRIES.validate_python(self._core.get("/countries").data)

    def get(self, code: str) -> Country:
        """One country by alpha-2 or alpha-3 code (``GET /countries/{code}``)."""
        if not code.isascii() or not code.isalpha() or len(code) not in {2, 3}:
            msg = f"country code must be ISO 3166-1 alpha-2 or alpha-3, got {code!r}"
            raise ValueError(msg)
        return Country.model_validate(self._core.get(f"/countries/{code.upper()}").data)


class Sources(_Resource):
    def list(self) -> builtins.list[Provider]:
        """Data sources with license, attribution and health (``GET /providers``)."""
        return _PROVIDERS.validate_python(self._core.get("/providers").data)


class WorldNexus:
    """A client for one WorldNexus instance's public API (``GET`` only).

    ``api_url`` defaults to ``WORLDNEXUS_API_URL`` or ``http://localhost:8000``;
    ``api_key`` defaults to ``WORLDNEXUS_API_KEY`` (optional: without a key the
    anonymous rate limit applies). Answers 429, 502, 503 and 504, timeouts and
    connection failures are retried ``max_retries`` times with exponential backoff
    and ``Retry-After``. Use it as a context manager or call :meth:`close`.
    """

    def __init__(
        self,
        api_url: str | None = None,
        api_key: str | None = None,
        *,
        timeout: float = 15.0,
        max_retries: int = 2,
        max_retry_wait: float = 30.0,
        transport: httpx2.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._core = HttpCore(
            api_url,
            api_key,
            timeout=timeout,
            max_retries=max_retries,
            max_retry_wait=max_retry_wait,
            transport=transport,
            sleep=sleep,
        )
        self.events = Events(self._core)
        self.earthquakes = Earthquakes(self._core)
        self.weather = Weather(self._core)
        self.countries = Countries(self._core)
        self.sources = Sources(self._core)

    @property
    def api_url(self) -> str:
        return self._core.api_url

    @property
    def has_api_key(self) -> bool:
        """Whether requests carry an API key (the key itself is never exposed)."""
        return self._core.has_api_key

    def status(self) -> Status:
        """Liveness, readiness and data sources of the instance."""
        liveness = Liveness.model_validate(self._core.get("/health").data)
        readiness = Readiness.model_validate(self._core.get("/health/ready").data)
        return Status(
            api_url=self.api_url,
            liveness=liveness,
            readiness=readiness,
            providers=self.sources.list(),
        )

    def close(self) -> None:
        self._core.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()
