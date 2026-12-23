"""The latest snapshot of each live layer, in Redis.

Live layers show the present only, so there is no history to keep: a snapshot
replaces the one before and expires when it is too old to be shown. Losing
Redis loses nothing that the next poll does not bring back.
"""

from datetime import timedelta
from typing import Final

from pydantic import AwareDatetime, BaseModel
from redis.asyncio import Redis

_PREFIX: Final = "worldnexus:live"


class Snapshot[T: BaseModel](BaseModel):
    fetched_at: AwareDatetime
    item: T


async def save[T: BaseModel](
    redis: Redis, slug: str, snapshot: Snapshot[T], max_age: timedelta
) -> None:
    await redis.set(f"{_PREFIX}:snapshot:{slug}", snapshot.model_dump_json(), ex=max_age)


async def load[T: BaseModel](redis: Redis, slug: str, model: type[T]) -> Snapshot[T] | None:
    raw = await redis.get(f"{_PREFIX}:snapshot:{slug}")
    return None if raw is None else Snapshot[model].model_validate_json(raw)  # type: ignore[valid-type]


async def claim_poll(redis: Redis, slug: str, interval_seconds: int) -> bool:
    """True once per interval: whoever gets it does the poll, so workers never double up."""
    return bool(await redis.set(f"{_PREFIX}:polled:{slug}", "1", nx=True, ex=interval_seconds))


async def retry_poll_in(redis: Redis, slug: str, seconds: int) -> None:
    """After a failure, allow the next poll sooner than the interval."""
    await redis.expire(f"{_PREFIX}:polled:{slug}", seconds)
