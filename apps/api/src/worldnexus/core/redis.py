"""Redis client construction and connectivity check."""

from redis.asyncio import Redis

from worldnexus.core.settings import Settings

_TIMEOUT_SECONDS = 2.0


def create_redis_client(settings: Settings) -> Redis:
    """Create an async Redis client with explicit timeouts."""
    return Redis.from_url(
        str(settings.redis_url),
        socket_connect_timeout=_TIMEOUT_SECONDS,
        socket_timeout=_TIMEOUT_SECONDS,
    )


async def ping_redis(client: Redis) -> bool:
    """Return True if Redis answers PING."""
    return bool(await client.ping())
