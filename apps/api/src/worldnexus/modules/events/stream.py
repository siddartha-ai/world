"""Live feed of newly stored events for ``GET /api/v1/stream/events`` (ADR-0034).

The feed follows ``(first_seen_at, id)``. Ingestion can commit an event a while
after it was first seen, so each poll also re-reads the last few minutes and
sends any event it has not sent yet ("late" events). Delivery is at least once
across reconnects: clients de-duplicate by event id.

Each poll opens its own short database session, so a long-lived stream never
holds a connection between polls.
"""

import asyncio
import base64
import binascii
import time
import uuid
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Final

from sqlalchemy.ext.asyncio import AsyncSession

from worldnexus.core.errors import AppError
from worldnexus.modules.events.read_repository import EventReadRepository
from worldnexus.modules.events.read_schemas import EventSummary
from worldnexus.modules.events.read_service import (
    EventFilters,
    _context,
    _summary,
    resolve_query,
)

LATE_WINDOW: Final = timedelta(minutes=5)
BATCH_SIZE: Final = 200
_MAX_REMEMBERED: Final = 5_000
_MIN_ID: Final = uuid.UUID(int=0)


class InvalidStreamPositionError(AppError):
    status_code = 422
    title = "Invalid stream position"
    code = "invalid_stream_position"


@dataclass(frozen=True, slots=True, order=True)
class StreamPosition:
    first_seen_at: datetime
    event_id: uuid.UUID

    def encode(self) -> str:
        raw = f"{self.first_seen_at.isoformat()}|{self.event_id}".encode()
        return base64.urlsafe_b64encode(raw).decode().rstrip("=")

    @classmethod
    def decode(cls, value: str) -> "StreamPosition":
        try:
            padded = value + "=" * (-len(value) % 4)
            moment, event_id = base64.urlsafe_b64decode(padded).decode().split("|")
            parsed = datetime.fromisoformat(moment)
            if parsed.tzinfo is None:
                raise ValueError("naive")
            return cls(first_seen_at=parsed, event_id=uuid.UUID(event_id))
        except (ValueError, binascii.Error, UnicodeDecodeError) as exc:
            raise InvalidStreamPositionError(
                detail="Last-Event-ID is not a stream position; reconnect without it."
            ) from exc

    @classmethod
    def at(cls, moment: datetime) -> "StreamPosition":
        return cls(first_seen_at=moment, event_id=_MIN_ID)


@dataclass(frozen=True, slots=True)
class StreamEvent:
    event: EventSummary
    position: StreamPosition


@dataclass(frozen=True, slots=True)
class Heartbeat:
    """Nothing new this poll; lets the client (and proxies) see the stream is alive."""


async def event_stream(
    session_factory: Callable[[], AbstractAsyncContextManager[AsyncSession]],
    filters: EventFilters,
    *,
    start: StreamPosition,
    poll_seconds: float,
    max_seconds: float,
    clock: Callable[[], float] = time.monotonic,
) -> AsyncIterator[StreamEvent | Heartbeat]:
    """Yield events first seen after ``start`` matching ``filters`` until
    ``max_seconds`` have passed, polling every ``poll_seconds``."""
    async with session_factory() as session:
        query = await resolve_query(session, filters)
    deadline = clock() + max_seconds
    position = start
    sent: dict[uuid.UUID, datetime] = {}
    while True:
        found: list[StreamEvent] = []
        async with session_factory() as session:
            repository = EventReadRepository(session)
            late_floor = position.first_seen_at - LATE_WINDOW
            late = (
                await repository.first_seen_after(
                    query,
                    after=(max(late_floor, start.first_seen_at), _MIN_ID),
                    until=(position.first_seen_at, position.event_id),
                    exclude=list(sent),
                    limit=BATCH_SIZE,
                )
                if len(sent) <= _MAX_REMEMBERED
                else []
            )
            fresh = await repository.first_seen_after(
                query,
                after=(position.first_seen_at, position.event_id),
                limit=BATCH_SIZE,
            )
            rows = [r for r in [*late, *fresh] if r.event.id not in sent]
            context = await _context(session, rows)
            for row in rows:
                here = StreamPosition(row.event.first_seen_at, row.event.id)
                sent[row.event.id] = row.event.first_seen_at
                position = max(position, here)
                found.append(StreamEvent(event=_summary(row, context), position=position))
        for item in found:
            yield item
        floor = position.first_seen_at - LATE_WINDOW
        sent = {k: v for k, v in sent.items() if v >= floor}
        remaining = deadline - clock()
        if remaining <= 0:
            return
        if len(fresh) == BATCH_SIZE:
            continue  # behind: read the next batch straight away
        if not found:
            yield Heartbeat()
        await asyncio.sleep(min(poll_seconds, remaining))
