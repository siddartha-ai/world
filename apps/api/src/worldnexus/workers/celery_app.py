"""The Celery application: broker, queues, task modules and the beat schedule.

Started by the ``worker`` and ``beat`` compose services::

    celery -A worldnexus.workers.celery_app worker -Q ingest,default
    celery -A worldnexus.workers.celery_app worker -Q analysis   # analysis-worker service
    celery -A worldnexus.workers.celery_app beat

Tasks are defined with ``shared_task`` in each module's ``tasks.py`` and listed
in ``TASK_MODULES``. Beat polls each **enabled** event and news provider every
``poll_interval_seconds`` (its metadata, or ``PROVIDER_<SLUG>_POLL_INTERVAL_SECONDS``).
Providers are polled only here, in the background, never from API requests.
The globe's live layers (ADR-0043) are checked every minute by one task, which polls those
whose interval has passed.
Beat also runs the intelligence processing pipeline every
``ANALYSIS_PIPELINE_INTERVAL_SECONDS`` on the ``analysis`` queue (ADR-0024), and a
heartbeat task through every queue each minute (workers/heartbeat.py, ADR-0037).
"""

from typing import Any, Final

from celery import Celery
from celery.signals import setup_logging
from pydantic import ValidationError

from worldnexus.core.logging import configure_logging
from worldnexus.core.settings import Settings, get_settings
from worldnexus.modules.events import event_providers
from worldnexus.modules.live import LIVE_LAYERS, poll_interval
from worldnexus.modules.news import news_providers
from worldnexus.modules.sources import BaseProvider, load_provider_config
from worldnexus.workers.heartbeat import (
    HEARTBEAT_INTERVAL_SECONDS,
    HEARTBEAT_TASK,
    MONITORED_QUEUES,
)

TASK_MODULES: Final = (
    "worldnexus.workers.tasks",
    "worldnexus.workers.heartbeat",
    "worldnexus.modules.events.tasks",
    "worldnexus.modules.news.tasks",
    "worldnexus.modules.analysis.tasks",
    "worldnexus.modules.live.tasks",
)
INGEST_QUEUE: Final = "ingest"
ANALYSIS_QUEUE: Final = "analysis"
ANALYSIS_TASK: Final = "analysis.run_pipeline"
DEFAULT_QUEUE: Final = "default"
INGEST_TASK: Final = "events.ingest_provider"
NEWS_INGEST_TASK: Final = "news.ingest_provider"
LIVE_TASK: Final = "live.refresh_due"
LIVE_CHECK_SECONDS: Final = 60.0
# A run that cannot finish in this time is stopped (budget waits and timeouts are bounded).
INGEST_SOFT_TIME_LIMIT_SECONDS: Final = 15 * 60


def beat_schedule(settings: Settings) -> dict[str, dict[str, Any]]:
    """One beat entry per enabled event or news provider that has a poll interval.

    A provider whose variables are invalid is left out (the status endpoint
    reports why); disabled providers are never scheduled.
    """
    schedule: dict[str, dict[str, Any]] = {}
    polled: list[tuple[type[BaseProvider[Any]], str]] = [
        *((provider, INGEST_TASK) for provider in event_providers()),
        *((provider, NEWS_INGEST_TASK) for provider in news_providers()),
    ]
    for provider, task in polled:
        try:
            config = load_provider_config(provider, settings)
        except ValidationError:
            continue
        interval = config.poll_interval_seconds
        if not config.enabled or interval is None:
            continue
        slug = provider.metadata.slug
        schedule[f"ingest:{slug}"] = {
            "task": task,
            "schedule": float(interval),
            "args": (slug,),
            # A poll that waited longer than one interval is pointless: the next one is due.
            "options": {"queue": INGEST_QUEUE, "expires": float(interval)},
        }
    if any(poll_interval(layer, settings) is not None for layer in LIVE_LAYERS):
        schedule["live:refresh"] = {
            "task": LIVE_TASK,
            "schedule": LIVE_CHECK_SECONDS,
            "options": {"queue": INGEST_QUEUE, "expires": LIVE_CHECK_SECONDS},
        }
    if settings.analysis_pipeline_enabled:
        every = float(settings.analysis_pipeline_interval_seconds)
        schedule["analysis:pipeline"] = {
            "task": ANALYSIS_TASK,
            "schedule": every,
            "options": {"queue": ANALYSIS_QUEUE, "expires": every},
        }
    # Background task monitoring (ADR-0037): a heartbeat through every queue.
    for queue in MONITORED_QUEUES:
        schedule[f"heartbeat:{queue}"] = {
            "task": HEARTBEAT_TASK,
            "schedule": HEARTBEAT_INTERVAL_SECONDS,
            "args": (queue,),
            "options": {"queue": queue, "expires": HEARTBEAT_INTERVAL_SECONDS},
        }
    return schedule


def celery_config(settings: Settings) -> dict[str, Any]:
    return {
        "broker_url": str(settings.redis_url),
        "broker_connection_retry_on_startup": True,
        "task_ignore_result": True,  # reports go to the ingestion run table and the logs
        "task_default_queue": DEFAULT_QUEUE,
        "task_routes": {
            "events.*": {"queue": INGEST_QUEUE},
            "news.*": {"queue": INGEST_QUEUE},
            "analysis.*": {"queue": ANALYSIS_QUEUE},
            "live.*": {"queue": INGEST_QUEUE},
        },
        "task_acks_late": True,
        "task_reject_on_worker_lost": True,
        "worker_prefetch_multiplier": 1,
        "task_soft_time_limit": INGEST_SOFT_TIME_LIMIT_SECONDS,
        "task_time_limit": INGEST_SOFT_TIME_LIMIT_SECONDS + 60,
        "timezone": "UTC",
        "enable_utc": True,
        "worker_hijack_root_logger": False,
        "beat_schedule": beat_schedule(settings),
    }


def create_celery_app(settings: Settings | None = None) -> Celery:
    """The Celery app. Without ``settings`` it reads the environment when first configured,
    so importing this module needs no configuration."""
    app = Celery("worldnexus", include=list(TASK_MODULES))
    if settings is not None:
        app.conf.update(celery_config(settings))
    else:

        def configure(sender: Celery, **_: object) -> None:
            sender.conf.update(celery_config(get_settings()))

        app.on_configure.connect(configure, weak=False)
    return app


@setup_logging.connect
def _configure_logging(**_: object) -> None:
    """Use the application's JSON logging instead of Celery's own."""
    configure_logging(get_settings().log_level)


celery_app = create_celery_app()
