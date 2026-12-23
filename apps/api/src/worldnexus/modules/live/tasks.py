"""Celery task for the live layers. Thin: it calls the service.

It runs every minute and polls only the layers that are due, so a fresh start
fills them within a minute instead of after a whole poll interval.
"""

import asyncio

from celery import shared_task

from worldnexus.core.redis import create_redis_client
from worldnexus.core.settings import get_settings
from worldnexus.modules.live.service import refresh_due_layers


@shared_task(name="live.refresh_due")
def refresh_due_task() -> dict[str, str]:
    """Poll the enabled live layers whose interval has passed."""

    async def run() -> dict[str, str]:
        settings = get_settings()
        redis = create_redis_client(settings)
        try:
            return await refresh_due_layers(settings=settings, redis=redis)
        finally:
            await redis.aclose()

    return asyncio.run(run())
