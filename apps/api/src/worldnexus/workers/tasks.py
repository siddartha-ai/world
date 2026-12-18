"""Housekeeping tasks that belong to no module."""

from celery import shared_task


@shared_task(name="workers.ping")
def ping() -> str:
    """No-op task to check that a worker is consuming the default queue."""
    return "pong"
