"""Celery tasks for the events module. Thin: they call the ingestion service.

Each provider is its own task, so one provider failing, being slow or
rate-limited never delays or fails another. Tasks are idempotent: records are
upserted by ``(source, external_id)`` and a Redis lock stops two workers from
ingesting the same provider at once.
"""

import asyncio
from typing import Any

from celery import Task, shared_task

from worldnexus.core.settings import get_settings
from worldnexus.modules.events.ingestion import event_provider, run_ingestion


@shared_task(name="events.ingest_provider", bind=True)
def ingest_provider_task(self: Task[Any, Any], slug: str) -> dict[str, Any]:
    """Ingest one event provider now and return the run report."""
    provider = event_provider(slug)
    reports = asyncio.run(
        run_ingestion([provider], settings=get_settings(), task_id=self.request.id)
    )
    return reports[0].as_dict()
