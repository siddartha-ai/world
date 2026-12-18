"""MOCK PROVIDERS FOR TESTS. Not real sources, endpoints, terms or data.

These classes exercise the provider framework (ADR-0019) end to end against
``httpx2.MockTransport`` responses written in the tests. Every value is
invented (ADR-0010):

- slugs start with ``fixture-``;
- hosts and URLs are on ``example.org`` / ``example.com`` (reserved by RFC 2606);
- payloads are built by the tests below, not recorded from any provider.

Real providers use recorded real responses (tests/fixtures/<source>/) instead.
"""

from datetime import UTC, datetime, timedelta
from typing import Any

import httpx2
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from worldnexus.modules.sources import (
    AccessModel,
    AccessPolicy,
    Attribution,
    AuthKind,
    AuthSpec,
    BaseProvider,
    FetchWindow,
    NormalizationError,
    ProviderDomain,
    ProviderMetadata,
    ProviderSettings,
    RateWindow,
    RawRecord,
)

FEED_URL = "https://feed.example.org/v1/items"


def mock_metadata(
    slug: str = "fixture-open",
    *,
    auth: AuthSpec | None = None,
    access_model: AccessModel = AccessModel.OPEN,
    rate_limits: tuple[RateWindow, ...] = (RateWindow(requests=100, period_seconds=60),),
) -> ProviderMetadata:
    return ProviderMetadata(
        slug=slug,
        name=f"FIXTURE {slug}",
        description="Mock provider used only in tests.",
        domain=ProviderDomain.EVENTS,
        publisher="FIXTURE Publisher",
        homepage_url="https://example.org/",
        documentation_url="https://example.org/docs",
        terms_url="https://example.org/terms",
        attribution=Attribution(
            text="FIXTURE data courtesy of Example",
            url="https://example.org/",
            license="FIXTURE-LICENSE",
        ),
        access=AccessPolicy(model=access_model, rate_limits=rate_limits, notes="Mock quota."),
        auth=auth or AuthSpec(),
        allowed_hosts=frozenset({"feed.example.org", "mirror.example.org"}),
        review_doc="docs/data-sources/fixture.md",
    )


# -- the mock source's documented response format ---------------------------


class MockItem(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str = Field(min_length=1)
    title: str
    magnitude: float | None = None
    time: AwareDatetime
    url: str | None = None


class MockFeed(BaseModel):
    items: list[dict[str, Any]]  # Any: kept verbatim as raw payloads


class MockObservation(BaseModel):
    """What the mock provider normalizes to (a stand-in for a domain format)."""

    external_id: str
    title: str = Field(max_length=200)
    magnitude: float = Field(ge=0, le=10)
    occurred_at: AwareDatetime


class MockOpenProvider(BaseProvider[MockObservation]):
    metadata = mock_metadata()

    async def fetch(self, window: FetchWindow) -> list[RawRecord]:
        params: dict[str, str] = {}
        if window.start:
            params["since"] = window.start.isoformat()
        feed = await self.http.get_model(FEED_URL, MockFeed, params=params)
        records = []
        for raw in feed.items:
            item = self.validate(MockItem, raw)
            records.append(
                RawRecord(
                    external_id=item.id, payload=raw, source_url=item.url, published_at=item.time
                )
            )
        return records

    def normalize(self, record: RawRecord) -> MockObservation:
        assert isinstance(record.payload, dict)
        if record.payload.get("magnitude") is None:
            raise NormalizationError(self.slug, "magnitude missing; not guessed")
        return MockObservation(
            external_id=record.external_id,
            title=record.payload["title"],
            magnitude=record.payload["magnitude"],
            occurred_at=record.payload["time"],
        )


class MockKeyedSettings(ProviderSettings):
    region: str = "xa"


class MockKeyedProvider(MockOpenProvider):
    metadata = mock_metadata(
        "fixture-keyed",
        auth=AuthSpec(kind=AuthKind.API_KEY_HEADER, name="X-Api-Key"),
        access_model=AccessModel.FREEMIUM,
        rate_limits=(
            RateWindow(requests=2, period_seconds=60),
            RateWindow(requests=5, period_seconds=86_400),
        ),
    )
    settings_model = MockKeyedSettings


def item(
    external_id: str, *, magnitude: float | None = 4.2, minutes_ago: int = 5
) -> dict[str, Any]:
    when = datetime(2026, 1, 20, 12, 0, tzinfo=UTC) - timedelta(minutes=minutes_ago)
    return {
        "id": external_id,
        "title": f"FIXTURE item {external_id}",
        "magnitude": magnitude,
        "time": when.isoformat(),
        "url": f"https://feed.example.org/items/{external_id}",
    }


def json_response(
    body: object, status: int = 200, headers: dict[str, str] | None = None
) -> httpx2.Response:
    return httpx2.Response(status, json=body, headers=headers)
