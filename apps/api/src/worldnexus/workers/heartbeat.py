"""Worker heartbeats: proof that beat schedules tasks and each queue has a live worker.

Beat sends ``workers.heartbeat`` to every monitored queue each minute. The worker
that runs it writes the time to Redis under the queue's key. A stale or missing
heartbeat means beat is down, or no worker consumes that queue, or the queue is
so backed up that a one-line task waits for minutes; ``/metrics`` and
``/api/v1/admin/workers`` report its age (ADR-0037).
"""

from datetime import UTC, datetime
from typing import Final

from celery import shared_task
from redis import Redis as SyncRedis
from redis.asyncio import Redis

from worldnexus.core.settings import get_settings

HEARTBEAT_TASK: Final = "workers.heartbeat"
HEARTBEAT_INTERVAL_SECONDS: Final = 60.0
# Queues the compose services consume (worker: ingest + default, analysis-worker: analysis).
MONITORED_QUEUES: Final = ("ingest", "default", "analysis")
_KEY_PREFIX: Final = "worldnexus:worker:heartbeat:"
_TTL_SECONDS: Final = 24 * 3600


def heartbeat_key(queue: str) -> str:
    return f"{_KEY_PREFIX}{queue}"


@shared_task(name=HEARTBEAT_TASK, ignore_result=True)
def heartbeat(queue: str) -> None:
    """Record that a worker consuming ``queue`` is alive now."""
    if queue not in MONITORED_QUEUES:
        return
    client = SyncRedis.from_url(
        str(get_settings().redis_url), socket_connect_timeout=2, socket_timeout=2
    )
    try:
        client.set(heartbeat_key(queue), datetime.now(UTC).isoformat(), ex=_TTL_SECONDS)
    finally:
        client.close()


async def read_heartbeats(redis: Redis) -> dict[str, datetime | None]:
    """The last heartbeat per monitored queue (None: none in the last day). Raises
    RedisError if Redis cannot be read."""
    values = await redis.mget([heartbeat_key(q) for q in MONITORED_QUEUES])
    beats: dict[str, datetime | None] = {}
    for queue, raw in zip(MONITORED_QUEUES, values, strict=True):
        text = raw.decode() if isinstance(raw, bytes) else raw
        try:
            beats[queue] = datetime.fromisoformat(text) if isinstance(text, str) else None
        except ValueError:
            beats[queue] = None
    return beats
