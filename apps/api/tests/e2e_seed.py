"""Seed the end-to-end test database from recorded real data (e2e/README.md).

    python -m tests.e2e_seed            # (re)create worldnexus_e2e and fill it

Drops and recreates a separate database (``<DATABASE_URL's name>_e2e``, never the
development database itself), migrates it, and runs the normal pipeline on it:

1. ingests the recorded GDELT 2.0 export in ``tests/fixtures/gdelt-events`` (778
   real rows captured 2026-12-18 07:26 UTC, see its README) through the real
   connector, replayed by a mock transport, so no live service is called, with the
   article videos of the matching Global Knowledge Graph excerpt;
2. ingests the headlines of the same quarter hour from an excerpt of GDELT's Global
   Knowledge Graph (``tests/fixtures/gdelt-articles``);
3. runs the intelligence pipeline rule-only (no language model).

Ingestion time is set to the capture time, which is when the data was fetched.
Prints the database URL with the password hidden. Test code, not shipped.
"""

import asyncio
import io
import os
import sys
import zipfile
from datetime import UTC, datetime

import httpx2
import psycopg
from alembic import command
from psycopg import sql
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from tests.integration.db.conftest import alembic_config
from tests.unit.connectors.conftest import fixture_bytes, recorded_headlines
from worldnexus.core.redis import create_redis_client
from worldnexus.core.settings import Settings
from worldnexus.db.engine import UTC_SESSION_OPTIONS
from worldnexus.modules.analysis import run_pipeline
from worldnexus.modules.events import ingest_provider
from worldnexus.modules.events.connectors.gdelt_events import (
    BUCKET_PREFIX,
    LASTUPDATE_URL,
    GdeltEventsProvider,
)
from worldnexus.modules.news import ingest_news, news_provider

GDELT_EXPORT = "20261218073000.export.CSV.zip"
GDELT_GKG = "20261218073000.gkg.csv.zip"  # served from the recorded excerpt
CAPTURED_AT = datetime(2026, 12, 18, 7, 26, 16, tzinfo=UTC)  # lastupdate.txt Date header


def e2e_database_url(settings: Settings) -> str:
    """The development URL with ``_e2e`` appended to the database name."""
    url = make_url(str(settings.database_url))
    return url.set(database=f"{url.database}_e2e").render_as_string(hide_password=False)


def _recreate(settings: Settings, target: str) -> None:
    admin = make_url(str(settings.database_url))
    name = make_url(target).database
    assert name and name.endswith("_e2e"), "refusing to drop a database not named *_e2e"
    with psycopg.connect(
        host=admin.host,
        port=admin.port or 5432,
        user=admin.username,
        password=admin.password,
        dbname=admin.database,
        autocommit=True,
    ) as connection:
        connection.execute(
            sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name))
        )
        connection.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))


def _recorded_gdelt(request: httpx2.Request) -> httpx2.Response:
    url = str(request.url)
    if url == LASTUPDATE_URL:
        return httpx2.Response(200, content=fixture_bytes("gdelt-events", "lastupdate.txt"))
    if url == BUCKET_PREFIX + GDELT_EXPORT:
        return httpx2.Response(200, content=fixture_bytes("gdelt-events", GDELT_EXPORT))
    if url == BUCKET_PREFIX + GDELT_GKG:
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr(
                GDELT_GKG.removesuffix(".zip"),
                fixture_bytes("gdelt-events", "20261218073000.gkg.excerpt.csv"),
            )
        return httpx2.Response(200, content=buffer.getvalue())
    return httpx2.Response(404)


async def _fill(settings: Settings) -> None:
    engine = create_async_engine(
        str(settings.database_url), connect_args={"options": UTC_SESSION_OPTIONS}
    )
    redis = create_redis_client(settings)
    try:
        report = await ingest_provider(
            GdeltEventsProvider,
            settings=settings,
            session_factory=async_sessionmaker(engine, expire_on_commit=False),
            redis=redis,
            transport=httpx2.MockTransport(_recorded_gdelt),
            now=lambda: CAPTURED_AT,
        )
        print(f"ingest gdelt-events: {report.status}, {report.events_created} events created")
        if report.status != "succeeded":
            raise SystemExit(f"ingestion did not succeed: {report.reason}")
        news = await ingest_news(
            news_provider("gdelt-articles"),
            settings=settings,
            session_factory=async_sessionmaker(engine, expire_on_commit=False),
            redis=redis,
            transport=httpx2.MockTransport(recorded_headlines),
            now=lambda: CAPTURED_AT,
        )
        print(f"ingest gdelt-articles: {news.status}, {news.articles_created} headlines created")
        if news.status != "succeeded":
            raise SystemExit(f"news ingestion did not succeed: {news.reason}")
        while True:
            analysis = await run_pipeline(settings=settings, limit=500, worker="e2e-seed")
            if analysis.claimed == 0:
                break
            print(f"analysis: {analysis.outcomes}")
    finally:
        await redis.aclose()
        await engine.dispose()


def main() -> int:
    base = Settings()
    target = e2e_database_url(base)
    _recreate(base, target)
    command.upgrade(alembic_config(target), "head")
    # The connectors are disabled by default; they read only the recorded files here.
    os.environ["PROVIDER_GDELT_EVENTS_ENABLED"] = "true"
    os.environ["PROVIDER_GDELT_ARTICLES_ENABLED"] = "true"
    settings = base.model_copy(update={"database_url": target})
    asyncio.run(_fill(settings))
    print(f"seeded {make_url(target).render_as_string(hide_password=True)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
