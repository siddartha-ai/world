"""Celery tasks for the analysis module. Thin: they call the pipeline engine.

Runs on the ``analysis`` queue, isolated from ingestion (ADR-0014, ADR-0024).
Idempotent: jobs are unique per record version and claimed with
``FOR UPDATE SKIP LOCKED``, so overlapping runs never process a job twice.
"""

import asyncio
import socket

from celery import shared_task

from worldnexus.core.settings import get_settings
from worldnexus.modules.analysis.engine import run_pipeline


@shared_task(name="analysis.run_pipeline")
def run_pipeline_task() -> dict[str, object]:
    """Enqueue changed source records and process one batch of due jobs."""
    report = asyncio.run(
        run_pipeline(settings=get_settings(), worker=f"celery@{socket.gethostname()}")
    )
    return report.as_dict()
