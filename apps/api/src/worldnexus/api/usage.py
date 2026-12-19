"""API usage counters (ADR-0034): requests per day, client, route and status.

One Redis hash per UTC day (``worldnexus:api:usage:<YYYYMMDD>``), kept 40 days.
Fields are ``<client>\\t<METHOD> <route template>\\t<status>``, where the client
is ``anonymous`` or ``key:<prefix>`` (never an IP address) and the route is the
matched template (``/api/v1/events/{event_id}``), so the number of fields stays
bounded. Counting never fails a request: Redis errors are logged and dropped.
"""

import logging
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Final

from redis.asyncio import Redis
from redis.exceptions import RedisError

logger = logging.getLogger(__name__)

_KEY: Final = "worldnexus:api:usage:{day}"
_RETENTION_SECONDS: Final = 40 * 86_400
UNMATCHED: Final = "(unmatched)"


def _key(day: date) -> str:
    return _KEY.format(day=day.strftime("%Y%m%d"))


async def record_usage(
    redis: Redis, *, day: date, client: str, method: str, route: str, status: int
) -> None:
    key = _key(day)
    try:
        async with redis.pipeline(transaction=False) as pipe:
            pipe.hincrby(key, f"{client}\t{method} {route}\t{status}", 1)
            pipe.expire(key, _RETENTION_SECONDS)
            await pipe.execute()
    except RedisError:
        logger.warning("usage counter unavailable")


@dataclass(slots=True)
class DayUsage:
    day: date
    total: int = 0
    by_client: Counter[str] = field(default_factory=Counter)
    by_route: Counter[str] = field(default_factory=Counter)
    by_status: Counter[int] = field(default_factory=Counter)


async def read_usage(redis: Redis, *, today: date, days: int) -> list[DayUsage]:
    """Usage for ``days`` UTC days ending ``today``, newest first. Raises RedisError."""
    result: list[DayUsage] = []
    for offset in range(days):
        day = today - timedelta(days=offset)
        usage = DayUsage(day=day)
        raw: dict[bytes | str, bytes | str] = await redis.hgetall(_key(day))
        for name, value in raw.items():
            text = name.decode() if isinstance(name, bytes) else name
            count = int(value)
            client, route, status = ([*text.split("\t"), "", "", "0"])[:3]
            usage.total += count
            usage.by_client[client] += count
            usage.by_route[route] += count
            usage.by_status[int(status) if status.isdigit() else 0] += count
        result.append(usage)
    return result
