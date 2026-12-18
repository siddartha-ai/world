# ADR-0006: Redis and Celery for background work

- **Status:** Accepted
- **Date:** 2026-12-17
- **Deciders:** WorldNexus maintainers

## Context

Ingestion runs on schedules per source, needs retries and backoff, must not run
concurrently for the same source, and AI analysis jobs can be slow. This work
must not run inside API request handlers.

## Decision

- **Celery** for background tasks and **Celery beat** for schedules.
- **Redis** (`redis:8.12-alpine` locally) as broker, result backend, cache and
  lock store.
- Queues: `ingest` (source polling), `default` (enrichment, housekeeping),
  `analysis` (AI jobs, isolated so they cannot starve ingestion).
- Tasks are idempotent, take a per-source Redis lock, and use exponential
  backoff with jitter. Task bodies are thin: they call module services.
- Redis holds no data that cannot be rebuilt; Postgres is the source of truth.

## Consequences

- Mature, well-documented tooling with retries, routing, and scheduling.
- Celery is synchronous; tasks use the sync SQLAlchemy engine (see ADR-0004).
  *Superseded by [ADR-0020](0020-ingestion-pipeline.md): tasks run the async
  pipeline with `asyncio.run` and the async engine.*
- Beat must run as a single instance to avoid duplicate schedules.

## Alternatives considered

- **RQ / Dramatiq / arq:** simpler, but weaker scheduling (RQ, Dramatiq) or
  async-only (arq). Celery's ecosystem wins for scheduled ingestion.
- **Postgres-based queue:** fewer moving parts, but we need Redis for caching
  anyway, and Celery support is first class.
- **Kafka/streaming:** unnecessary at minute-level freshness.
