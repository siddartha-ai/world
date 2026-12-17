# ADR-0004: Backend: Python, FastAPI, SQLAlchemy 2, Alembic, psycopg 3

- **Status:** Accepted
- **Date:** 2026-12-17
- **Deciders:** WorldNexus maintainers

## Context

The backend serves a typed JSON API, runs scheduled ingestion, and will host AI
analysis, where the Python ecosystem is strongest. It needs first-class
support for PostgreSQL/PostGIS and typed code.

## Decision

- **Python 3.13** as the minimum runtime, fully type-annotated, checked with
  mypy in strict mode.
- **FastAPI** for HTTP, with **Pydantic v2** models for all request/response
  schemas and settings.
- **SQLAlchemy 2.x** ORM using typed `Mapped[]` declarations; **Alembic** for
  migrations; **GeoAlchemy2** for PostGIS column types.
- **psycopg 3** as the single PostgreSQL driver: async engine for the API,
  sync engine for Celery tasks (`postgresql+psycopg://`). One driver means one
  set of type adapters and connection behaviors.
- The app is built with an application factory (`create_app(settings)`) so tests
  can construct it with test settings.

## Consequences

- Strong typing end to end (Pydantic + SQLAlchemy 2 typing + mypy strict).
- Automatic OpenAPI document drives the generated frontend client.
- Async API with sync workers means two session factories; both live in
  `worldnexus.db` and are the only way to get a session.
- Python is slower than Go/Rust for CPU-heavy work. Heavy spatial work is
  pushed into PostGIS; profiling decides if anything else needs moving.

## Alternatives considered

- **Django + DRF/GeoDjango:** batteries included and strong GIS, but heavier,
  less natural for async and typed Pydantic contracts.
- **asyncpg driver:** fast, but async-only, so Celery would need a second driver.
- **Node.js/NestJS backend:** one language across the stack, but a weaker
  ecosystem for geospatial analysis and ML.
