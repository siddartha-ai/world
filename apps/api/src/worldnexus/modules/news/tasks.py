"""Celery task for the news module. Thin and idempotent: it calls the ingestion service."""

import asyncio
from typing import Any

from celery import Task, shared_task

from worldnexus.core.settings import get_settings
from worldnexus.modules.news.ingestion import news_provider, run_news_ingestion


@shared_task(name="news.ingest_provider", bind=True)
def ingest_news_task(self: Task[Any, Any], slug: str) -> dict[str, Any]:
    """Ingest one news provider now and return the run report."""
    reports = asyncio.run(
        run_news_ingestion([news_provider(slug)], settings=get_settings(), task_id=self.request.id)
    )
    return reports[0].as_dict()
