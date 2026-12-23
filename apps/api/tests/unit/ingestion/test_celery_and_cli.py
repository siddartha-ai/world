"""The Celery app, beat schedule, ingestion task and manual command, without a broker."""

from typing import Any

import pytest

from worldnexus import ingest
from worldnexus.core.settings import Settings
from worldnexus.modules.events import IngestionReport, event_provider, event_providers
from worldnexus.modules.events import tasks as event_tasks
from worldnexus.modules.news import NewsReport, news_provider, news_providers
from worldnexus.modules.news import tasks as news_tasks
from worldnexus.workers.celery_app import INGEST_QUEUE, beat_schedule, create_celery_app

SLUGS = (
    "cisa-kev",
    "gdacs-alerts",
    "gdelt-events",
    "nvd-cves",
    "nws-alerts",
    "open-meteo",
    "usgs-earthquakes",
)
NEWS_SLUGS = ("gdelt-articles",)


@pytest.fixture(autouse=True)
def all_disabled(monkeypatch: pytest.MonkeyPatch) -> None:
    for slug in (*SLUGS, *NEWS_SLUGS):
        prefix = f"PROVIDER_{slug.upper().replace('-', '_')}_"
        monkeypatch.setenv(f"{prefix}ENABLED", "false")
        monkeypatch.delenv(f"{prefix}POLL_INTERVAL_SECONDS", raising=False)


def test_the_providers_are_registered() -> None:
    assert sorted(p.metadata.slug for p in event_providers()) == list(SLUGS)
    assert sorted(p.metadata.slug for p in news_providers()) == list(NEWS_SLUGS)
    for provider in [*event_providers(), *news_providers()]:
        assert provider.metadata.review_doc == f"docs/data-sources/{provider.metadata.slug}.md"


def test_unknown_provider_is_a_lookup_error() -> None:
    with pytest.raises(LookupError, match="nope"):
        event_provider("nope")
    with pytest.raises(LookupError, match="usgs-earthquakes"):
        news_provider("usgs-earthquakes")


def test_beat_schedules_only_enabled_providers(
    offline_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    def ingest_entries(schedule: dict[str, Any]) -> list[str]:
        return sorted(name for name in schedule if name.startswith("ingest:"))

    assert ingest_entries(beat_schedule(offline_settings)) == []

    monkeypatch.setenv("PROVIDER_USGS_EARTHQUAKES_ENABLED", "true")
    monkeypatch.setenv("PROVIDER_GDELT_EVENTS_ENABLED", "true")
    monkeypatch.setenv("PROVIDER_GDELT_EVENTS_POLL_INTERVAL_SECONDS", "1800")
    schedule = beat_schedule(offline_settings)

    assert ingest_entries(schedule) == ["ingest:gdelt-events", "ingest:usgs-earthquakes"]
    usgs = schedule["ingest:usgs-earthquakes"]
    assert usgs["task"] == "events.ingest_provider"
    assert usgs["args"] == ("usgs-earthquakes",)
    assert usgs["schedule"] == 300.0
    assert usgs["options"] == {"queue": INGEST_QUEUE, "expires": 300.0}
    assert schedule["ingest:gdelt-events"]["schedule"] == 1800.0


def test_beat_sends_news_providers_to_the_news_task(
    offline_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PROVIDER_GDELT_ARTICLES_ENABLED", "true")
    entry = beat_schedule(offline_settings)["ingest:gdelt-articles"]
    assert entry["task"] == "news.ingest_provider"
    assert entry["schedule"] == 900.0
    assert entry["options"] == {"queue": INGEST_QUEUE, "expires": 900.0}


def test_beat_sends_a_heartbeat_through_every_worker_queue(offline_settings: Settings) -> None:
    schedule = beat_schedule(offline_settings)
    for queue in ("ingest", "default", "analysis"):
        entry = schedule[f"heartbeat:{queue}"]
        assert entry["task"] == "workers.heartbeat"
        assert entry["args"] == (queue,)
        assert entry["options"] == {"queue": queue, "expires": 60.0}


def test_beat_checks_the_live_layers_only_when_one_is_enabled(
    offline_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    for slug in ("NASA_ISS", "NOAA_AURORA", "OPEN_METEO_CURRENT"):
        monkeypatch.setenv(f"PROVIDER_{slug}_ENABLED", "false")
    assert "live:refresh" not in beat_schedule(offline_settings)
    monkeypatch.setenv("PROVIDER_NASA_ISS_ENABLED", "true")
    entry = beat_schedule(offline_settings)["live:refresh"]
    assert entry["task"] == "live.refresh_due"
    assert entry["options"] == {"queue": INGEST_QUEUE, "expires": 60.0}


def test_invalid_provider_configuration_is_not_scheduled(
    offline_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PROVIDER_USGS_EARTHQUAKES_ENABLED", "true")
    monkeypatch.setenv("PROVIDER_USGS_EARTHQUAKES_POLL_INTERVAL_SECONDS", "5")  # below 60
    assert not [name for name in beat_schedule(offline_settings) if name.startswith("ingest:")]


def test_celery_app_routes_ingestion_to_its_queue(offline_settings: Settings) -> None:
    app = create_celery_app(offline_settings)
    app.loader.import_default_modules()
    assert {
        "events.ingest_provider",
        "workers.ping",
        "analysis.run_pipeline",
        "live.refresh_due",
    } <= set(app.tasks)
    assert app.conf.task_routes == {
        "events.*": {"queue": INGEST_QUEUE},
        "news.*": {"queue": INGEST_QUEUE},
        "analysis.*": {"queue": "analysis"},
        "live.*": {"queue": INGEST_QUEUE},
    }
    assert app.conf.broker_url == "redis://127.0.0.1:1/0"
    assert app.conf.enable_utc is True


def test_ingest_task_runs_the_pipeline_for_one_provider(
    offline_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: dict[str, Any] = {}

    async def fake_run(
        providers: list[Any], *, settings: Settings, task_id: str | None
    ) -> list[IngestionReport]:
        seen["slugs"] = [p.metadata.slug for p in providers]
        seen["task_id"] = task_id
        return [IngestionReport(provider="usgs-earthquakes", status="succeeded")]

    monkeypatch.setattr(event_tasks, "run_ingestion", fake_run)
    monkeypatch.setattr(event_tasks, "get_settings", lambda: offline_settings)

    result = event_tasks.ingest_provider_task.apply(args=("usgs-earthquakes",), task_id="t-1")

    assert result.get()["status"] == "succeeded"
    assert seen == {"slugs": ["usgs-earthquakes"], "task_id": "t-1"}


def test_news_task_runs_one_provider(
    offline_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def fake_run(
        providers: list[Any], *, settings: Settings, task_id: str | None
    ) -> list[NewsReport]:
        return [NewsReport(provider=providers[0].metadata.slug, status="succeeded")]

    monkeypatch.setattr(news_tasks, "run_news_ingestion", fake_run)
    monkeypatch.setattr(news_tasks, "get_settings", lambda: offline_settings)
    result = news_tasks.ingest_news_task.apply(args=("gdelt-articles",)).get()
    assert (result["provider"], result["status"]) == ("gdelt-articles", "succeeded")


def test_command_lists_providers(
    offline_settings: Settings, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(ingest, "get_settings", lambda: offline_settings)
    assert ingest.main(["list"]) == 0
    out = capsys.readouterr().out
    assert "usgs-earthquakes" in out
    assert "PROVIDER_USGS_EARTHQUAKES_ENABLED=true" in out


def test_command_refuses_unknown_providers_and_empty_all(
    offline_settings: Settings, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(ingest, "get_settings", lambda: offline_settings)
    assert ingest.main(["run", "nope"]) == 2
    assert ingest.main(["run", "--all"]) == 1  # nothing enabled: nothing fetched
    assert "No provider is enabled" in capsys.readouterr().err


def test_command_runs_named_providers(
    offline_settings: Settings, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    async def fake_run(providers: list[Any], *, settings: Settings) -> list[IngestionReport]:
        return [IngestionReport(provider=p.metadata.slug, status="failed") for p in providers]

    monkeypatch.setattr(ingest, "get_settings", lambda: offline_settings)
    monkeypatch.setattr(ingest, "run_ingestion", fake_run)
    assert ingest.main(["run", "usgs-earthquakes"]) == 1
    assert '"status": "failed"' in capsys.readouterr().out


def test_command_runs_news_and_event_providers_together(
    offline_settings: Settings, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    async def fake_events(providers: list[Any], *, settings: Settings) -> list[IngestionReport]:
        return [IngestionReport(provider=p.metadata.slug, status="succeeded") for p in providers]

    async def fake_news(providers: list[Any], *, settings: Settings) -> list[NewsReport]:
        return [NewsReport(provider=p.metadata.slug, status="succeeded") for p in providers]

    monkeypatch.setattr(ingest, "get_settings", lambda: offline_settings)
    monkeypatch.setattr(ingest, "run_ingestion", fake_events)
    monkeypatch.setattr(ingest, "run_news_ingestion", fake_news)
    assert ingest.main(["run", "cisa-kev", "gdelt-articles"]) == 0
    out = capsys.readouterr().out
    assert '"provider": "cisa-kev"' in out
    assert '"provider": "gdelt-articles"' in out


def test_command_enriches_pending_events(
    offline_settings: Settings, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    calls: list[tuple[int, bool]] = []

    async def fake_enrichment(
        *, settings: Settings, limit: int, reprocess_stale: bool
    ) -> dict[str, int]:
        calls.append((limit, reprocess_stale))
        return {"processed": 3, "grouped": 1}

    monkeypatch.setattr(ingest, "get_settings", lambda: offline_settings)
    monkeypatch.setattr(ingest, "run_enrichment", fake_enrichment)
    assert ingest.main(["enrich", "--limit", "50", "--stale"]) == 0
    assert calls == [(50, True)]
    assert '"processed": 3' in capsys.readouterr().out
