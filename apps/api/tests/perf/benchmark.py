"""Query performance benchmark on a large SYNTHETIC dataset (docs/operations/performance.md).

    python -m tests.perf.benchmark [--events 200000] [--explain]

Creates a throwaway ``<DATABASE_URL's name>_perf`` database, migrates it and
bulk-inserts ``--events`` labelled SYNTHETIC events (titles start with
"SYNTHETIC perf"), each with a primary location, a source record and an origin
link, spread over 90 days, all categories and the seeded countries. These rows
exist only to load the query planner; they are never shown as data and the
database is dropped at the end (``--keep`` keeps it).

Then it calls the read endpoints in process, prints the median of five calls each
and, with ``--explain``, the plan of every SQL statement slower than 50 ms.
"""

import argparse
import asyncio
import statistics
import sys
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx2
import psycopg
from alembic import command
from psycopg import sql
from sqlalchemy import event
from sqlalchemy.engine import make_url

from tests.integration.db.conftest import alembic_config
from worldnexus.core.settings import Settings
from worldnexus.main import create_app

NOW = datetime.now(UTC).replace(microsecond=0)

SEED_SQL = """
INSERT INTO sources_source (slug, name, kind, license, attribution, source_type)
VALUES ('synthetic-perf', 'SYNTHETIC perf source', 'api', 'fixture', 'fixture', 'unknown');

CREATE TEMP TABLE cats AS
  SELECT row_number() OVER () - 1 AS n, id FROM events_category WHERE parent_id IS NULL;
CREATE TEMP TABLE ctry AS
  SELECT row_number() OVER () - 1 AS n, id, iso_alpha2 FROM geo_country;

CREATE TEMP TABLE gen AS
  SELECT g AS n,
         uuidv7() AS event_id,
         uuidv7() AS record_id,
         %(now)s::timestamptz - (g * interval '90 days' / %(events)s) AS at,
         (SELECT id FROM cats WHERE cats.n = g %% (SELECT count(*) FROM cats)) AS category_id,
         (SELECT id FROM ctry WHERE ctry.n = (g * 7) %% (SELECT count(*) FROM ctry)) AS country_id,
         ((g * 37) %% 340) - 170 AS lon,
         ((g * 53) %% 160) - 80 AS lat
  FROM generate_series(1, %(events)s) AS g;

INSERT INTO sources_source_record
  (id, source_id, external_id, fetched_at, published_at, content_hash, payload)
SELECT record_id, (SELECT id FROM sources_source WHERE slug = 'synthetic-perf'),
       'synthetic-' || n, at, at, encode(sha256(n::text::bytea), 'hex'),
       '{"synthetic": true}'::jsonb
FROM gen;

INSERT INTO events_event
  (id, category_id, title, description, occurred_at, first_seen_at, last_updated_at,
   last_seen_at, country_id, severity_level)
SELECT event_id, category_id, 'SYNTHETIC perf event ' || n,
       'SYNTHETIC row for query planning, not data', at, at, at, at, country_id,
       (ARRAY['unknown','minor','moderate','severe','extreme'])[1 + n %% 5]
FROM gen;

INSERT INTO events_event_location (event_id, location, precision, role, is_primary, country_id)
SELECT event_id, ST_SetSRID(ST_MakePoint(lon, lat), 4326)::geography, 'exact', 'primary',
       true, country_id
FROM gen;

INSERT INTO events_event_source (event_id, source_record_id, role)
SELECT event_id, record_id, 'origin' FROM gen;

ANALYZE;
"""

REQUESTS: list[tuple[str, str, dict[str, str]]] = [
    ("events list (24h)", "/api/v1/events", {"start": (NOW - timedelta(days=1)).isoformat()}),
    ("events list (30d)", "/api/v1/events", {"start": (NOW - timedelta(days=30)).isoformat()}),
    ("events list, page 2", "/api/v1/events", {"limit": "50"}),
    ("events by country", "/api/v1/events", {"country": "FR"}),
    ("events search", "/api/v1/events", {"q": "event 12345"}),
    (
        "globe points (24h)",
        "/api/v1/events/points",
        {"start": (NOW - timedelta(days=1)).isoformat()},
    ),
    (
        "globe points (7d)",
        "/api/v1/events/points",
        {"start": (NOW - timedelta(days=7)).isoformat()},
    ),
    ("stats (24h)", "/api/v1/events/stats", {}),
    ("categories", "/api/v1/events/categories", {}),
    (
        "timeline (30d)",
        "/api/v1/events/timeline",
        {"start": (NOW - timedelta(days=30)).isoformat(), "end": NOW.isoformat()},
    ),
    ("country activity (30d)", "/api/v1/countries/activity", {}),
    ("country profile FR (30d)", "/api/v1/countries/FR/profile", {}),
    ("news feed", "/api/v1/news", {}),
    ("briefing (24h)", "/api/v1/analysis/briefing", {}),
    (
        "briefing (30d)",
        "/api/v1/analysis/briefing",
        {"start": (NOW - timedelta(days=30)).isoformat()},
    ),
]


def _admin_connect(settings: Settings) -> psycopg.Connection[Any]:
    url = make_url(str(settings.database_url))
    return psycopg.connect(
        host=url.host,
        port=url.port or 5432,
        user=url.username,
        password=url.password,
        dbname=url.database,
        autocommit=True,
    )


@asynccontextmanager
async def _client(settings: Settings) -> AsyncIterator[httpx2.AsyncClient]:
    app = create_app(settings)
    async with (
        app.router.lifespan_context(app),
        httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app), base_url="http://perf") as c,
    ):
        yield c


async def _measure(settings: Settings, explain: bool) -> None:
    statements: list[tuple[str, Any, float]] = []
    async with _client(settings) as client:
        engine = client._transport.app.state.resources.db_engine  # type: ignore[attr-defined]

        @event.listens_for(engine.sync_engine, "before_cursor_execute")
        def _start(
            conn: Any, cursor: Any, statement: str, params: Any, context: Any, many: bool
        ) -> None:
            conn.info["t0"] = time.perf_counter()

        @event.listens_for(engine.sync_engine, "after_cursor_execute")
        def _end(
            conn: Any, cursor: Any, statement: str, params: Any, context: Any, many: bool
        ) -> None:
            statements.append((statement, params, time.perf_counter() - conn.info["t0"]))

        print(f"{'request':32} {'median ms':>10} {'status':>7}")
        for label, path, params in REQUESTS:
            timings, status = [], 0
            for _ in range(5):
                started = time.perf_counter()
                response = await client.get(path, params=params)
                timings.append((time.perf_counter() - started) * 1000)
                status = response.status_code
            print(f"{label:32} {statistics.median(timings):10.1f} {status:>7}")
        if explain:
            slow = {s: p for s, p, d in statements if d > 0.05}
            async with engine.connect() as conn:
                for statement, params in slow.items():
                    print("\n--- slow statement:\n", statement[:400])
                    rows = await conn.exec_driver_sql(
                        "EXPLAIN (ANALYZE, BUFFERS) " + statement, params
                    )
                    for (line,) in rows:
                        print("   ", line[:160])


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--events", type=int, default=200_000)
    parser.add_argument("--explain", action="store_true")
    parser.add_argument("--keep", action="store_true")
    parser.add_argument("--reuse", action="store_true", help="measure a database kept by --keep")
    args = parser.parse_args()
    base = Settings()
    url = make_url(str(base.database_url))
    name = f"{url.database}_perf"
    target = url.set(database=name).render_as_string(hide_password=False)
    perf = base.model_copy(update={"database_url": target})
    if args.reuse:
        asyncio.run(_measure(perf, args.explain))
        return 0
    with _admin_connect(base) as admin:
        admin.execute(
            sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name))
        )
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    try:
        command.upgrade(alembic_config(target), "head")
        started = time.perf_counter()
        with _admin_connect(perf) as conn, psycopg.ClientCursor(conn) as cur:
            # Client-side binding: the server-side protocol refuses several statements at once.
            cur.execute(SEED_SQL, {"now": NOW, "events": args.events})
        print(f"seeded {args.events} SYNTHETIC events in {time.perf_counter() - started:.0f}s")
        asyncio.run(_measure(perf, args.explain))
    finally:
        if not args.keep:
            with _admin_connect(base) as admin:
                admin.execute(
                    sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name))
                )
    return 0


if __name__ == "__main__":
    sys.exit(main())
