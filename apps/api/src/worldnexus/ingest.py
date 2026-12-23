"""Manual ingestion for development: ``python -m worldnexus.ingest`` (``make ingest``).

Runs the same pipeline as the scheduled Celery tasks, in this process, and
prints each run's report as JSON. The provider must be enabled
(``PROVIDER_<SLUG>_ENABLED=true``); the command never bypasses that, rate
limits or terms.

    python -m worldnexus.ingest list                 # providers, enabled or not
    python -m worldnexus.ingest run usgs-earthquakes # one or more slugs
    python -m worldnexus.ingest run --all            # every enabled provider
    python -m worldnexus.ingest runs gdelt-events    # recent runs and their statistics
    python -m worldnexus.ingest enrich               # enrich + deduplicate events never processed
    python -m worldnexus.ingest enrich --stale       # ...and those from an older pipeline version

Ingestion enriches and deduplicates new and changed events itself (ADR-0021);
``enrich`` is for events stored before that, or after a pipeline version change.
"""

import argparse
import asyncio
import json
import sys
from collections.abc import Sequence
from dataclasses import asdict
from typing import Any

from pydantic import ValidationError

from worldnexus.core.logging import configure_logging
from worldnexus.core.settings import Settings, get_settings
from worldnexus.db.engine import create_async_db_engine
from worldnexus.db.session import create_async_session_factory
from worldnexus.modules.events import (
    IngestionReport,
    event_provider,
    event_providers,
    run_enrichment,
    run_ingestion,
)
from worldnexus.modules.news import NewsReport, news_provider, news_providers, run_news_ingestion
from worldnexus.modules.sources import BaseProvider, load_provider_config, recent_runs


def _providers() -> list[type[BaseProvider[Any]]]:
    """Every provider this command can run: event providers, then news providers."""
    return [*event_providers(), *news_providers()]


def _list(settings: Settings) -> int:
    for provider in _providers():
        metadata = provider.metadata
        try:
            config = load_provider_config(provider, settings)
            state = "enabled" if config.enabled else "disabled"
            interval = config.poll_interval_seconds
        except ValidationError:
            state, interval = "invalid configuration", metadata.poll_interval_seconds
        hint = f"  (set {metadata.env_prefix}ENABLED=true)" if state == "disabled" else ""
        print(f"{metadata.slug:<20} {state:<22} polls every {interval}s{hint}")
    return 0


def _run(settings: Settings, slugs: Sequence[str], run_all: bool) -> int:
    if run_all:
        slugs = [p.metadata.slug for p in _providers() if _enabled(p, settings)]
        if not slugs:
            print("No provider is enabled; see `list`.", file=sys.stderr)
            return 1
    news = {p.metadata.slug for p in news_providers()}
    try:
        events = [event_provider(slug) for slug in slugs if slug not in news]
        headlines = [news_provider(slug) for slug in slugs if slug in news]
    except LookupError as exc:
        print(exc, file=sys.stderr)
        return 2
    reports: list[IngestionReport | NewsReport] = [
        *(asyncio.run(run_ingestion(events, settings=settings)) if events else []),
        *(asyncio.run(run_news_ingestion(headlines, settings=settings)) if headlines else []),
    ]
    for report in reports:
        print(json.dumps(report.as_dict(), indent=2, default=str))
    return 0 if all(r.status in {"succeeded", "partial", "skipped"} for r in reports) else 1


def _enabled(provider: type[BaseProvider[Any]], settings: Settings) -> bool:
    try:
        return load_provider_config(provider, settings).enabled
    except ValidationError:
        return False


async def _runs(settings: Settings, slug: str, limit: int) -> int:
    engine = create_async_db_engine(settings)
    try:
        async with create_async_session_factory(engine)() as session:
            runs = await recent_runs(session, slug, limit=limit)
    finally:
        await engine.dispose()
    if not runs:
        print(f"No runs recorded for {slug!r}.", file=sys.stderr)
    for run in runs:
        print(json.dumps(asdict(run), default=str))
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m worldnexus.ingest", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="list providers and whether they are enabled")
    run = commands.add_parser("run", help="ingest providers now")
    run.add_argument("slugs", nargs="*", help="provider slugs, e.g. usgs-earthquakes")
    run.add_argument("--all", action="store_true", help="every enabled provider")
    runs = commands.add_parser("runs", help="show a provider's recent ingestion runs")
    runs.add_argument("slug")
    runs.add_argument("--limit", type=int, default=10)
    enrich = commands.add_parser("enrich", help="enrich and deduplicate unprocessed events")
    enrich.add_argument("--limit", type=int, default=10_000, help="at most this many events")
    enrich.add_argument(
        "--stale", action="store_true", help="also events enriched by an older version"
    )
    args = parser.parse_args(argv)

    settings = get_settings()
    configure_logging(settings.log_level)
    if args.command == "list":
        return _list(settings)
    if args.command == "run":
        if not args.slugs and not args.all:
            parser.error("name at least one provider, or use --all")
        return _run(settings, args.slugs, args.all)
    if args.command == "enrich":
        totals = asyncio.run(
            run_enrichment(settings=settings, limit=args.limit, reprocess_stale=args.stale)
        )
        print(json.dumps({"processed": 0, "grouped": 0, **totals}))
        return 0
    return asyncio.run(_runs(settings, args.slug, args.limit))


if __name__ == "__main__":
    sys.exit(main())
