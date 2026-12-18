"""Builders for test rows. Every value is labelled ``fixture`` (ADR-0010).

Country codes use the ISO 3166 user-assigned range (XA-XZ / XAA-XZZ), which
no real country holds. Coordinates and times are arbitrary test inputs, not
observations of anything real.
"""

import hashlib
import json
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from worldnexus.modules.events.models import (
    Event,
    EventCategory,
    EventSourceRole,
    LocationPrecision,
    LocationRole,
)
from worldnexus.modules.events.repository import CategoryRepository, EventRepository
from worldnexus.modules.geo.models import Country
from worldnexus.modules.sources.models import Source, SourceKind, SourceRecord
from worldnexus.modules.sources.repository import RecordUpsert, SourceRecordRepository

FIXTURE_TIME = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)


def unique(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:10]}"


def content_hash(payload: object) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


async def make_source(session: AsyncSession, **overrides: Any) -> Source:  # Any: model kwargs
    values: dict[str, Any] = {  # Any: heterogeneous column values
        "slug": unique("fixture"),
        "name": "Fixture source",
        "kind": SourceKind.FEED,
        "license": "fixture: test data, not a real license",
        "attribution": "fixture: test data, not real",
    }
    values.update(overrides)
    source = Source(**values)
    session.add(source)
    await session.flush()
    return source


async def make_record(
    session: AsyncSession, source: Source, *, external_id: str | None = None
) -> SourceRecord:
    payload = {"fixture": True, "id": external_id or unique("item")}
    record, _ = await SourceRecordRepository(session).upsert(
        RecordUpsert(
            source_id=source.id,
            external_id=str(payload["id"]),
            fetched_at=FIXTURE_TIME,
            content_hash=content_hash(payload),
            payload=payload,
        )
    )
    return record


async def make_country(session: AsyncSession, letter: str = "A") -> Country:
    country = Country(
        iso_alpha2=f"X{letter}", iso_alpha3=f"XX{letter}", name=f"Fixture country {letter}"
    )
    session.add(country)
    await session.flush()
    return country


async def make_category(session: AsyncSession, **overrides: Any) -> EventCategory:  # Any: kwargs
    values: dict[str, Any] = {"slug": unique("fixture"), "name": "Fixture category"}  # Any: kwargs
    values.update(overrides)
    return await CategoryRepository(session).add(EventCategory(**values))


async def make_event(
    session: AsyncSession,
    *,
    category: EventCategory | None = None,
    occurred_at: datetime = FIXTURE_TIME,
    lat: float | None = None,
    lon: float | None = None,
    record: SourceRecord | None = None,
    **overrides: Any,  # Any: model kwargs
) -> Event:
    """An event, optionally with a primary point and an origin source record."""
    category = category or await make_category(session)
    repository = EventRepository(session)
    event = await repository.add(
        Event(
            category_id=category.id,
            title=overrides.pop("title", "Fixture event"),
            occurred_at=occurred_at,
            **overrides,
        )
    )
    if lat is not None and lon is not None:
        await repository.add_location(
            event,
            lat=lat,
            lon=lon,
            precision=LocationPrecision.EXACT,
            role=LocationRole.PRIMARY,
            is_primary=True,
        )
    if record is not None:
        await repository.link_source_record(
            event, source_record_id=record.id, role=EventSourceRole.ORIGIN
        )
    return event
