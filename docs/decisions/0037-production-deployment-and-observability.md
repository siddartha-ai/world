# ADR-0037: Production deployment, observability and performance baseline

- **Status:** Accepted
- **Date:** 2026-12-19
- **Deciders:** WorldNexus maintainers (requested by the project owner)

## Context

Playbook Prompt 28 asked for performance work (indexes, slow-query analysis,
caching where justified, pagination, globe rendering, code splitting, fewer
requests, Docker images, connection pooling, background task monitoring),
observability (structured logs, error tracking, API latency, provider
availability, ingestion success, database connections, worker health) and a
deployable production setup (images, compose, reverse proxy, HTTPS, environment
validation, migrations, backup and restore, health checks, rollback) with VPS
and managed-hosting instructions, tested from a clean environment, without
exposing credentials or debug endpoints. The security audit
([docs/security/audit-2026-12.md](../security/audit-2026-12.md)) left four
production items open: WN-SEC-06 (superuser database role), WN-SEC-07
(root containers, no health checks), WN-SEC-08 (Redis without a password) and
WN-SEC-09 (proxy-unaware rate limiting).

## Decision

1. **Metrics: Prometheus text format at `GET /metrics`** with
   `prometheus-client` (new runtime dependency, Apache-2.0, no transitive
   dependencies). Its own registry, so only WorldNexus metrics appear:
   request count and latency histogram by method, route template and status;
   unhandled errors by exception type; provider status and last success;
   ingestion runs per provider and status over 24 hours; analysis jobs by
   status; the API's connection pool; worker heartbeat age per queue; and
   whether each metrics source (database, Redis) answered. Gauges are read at
   scrape time from the same functions the API already uses, so there is no
   second bookkeeping path. `/metrics` is not in the OpenAPI document, is never
   routed by the reverse proxy, answers 404 when `METRICS_ENABLED=false`, and
   requires `Authorization: Bearer $METRICS_TOKEN` when the token is set.
   Production refuses to start with metrics on and no token.
2. **Error tracking stays in the logs.** Unhandled errors are already logged as
   structured JSON with the request ID and returned as Problem Details; they are
   now also counted (`worldnexus_unhandled_errors_total`). No third-party error
   service is added: it would send request data off the host, and any log
   pipeline (Loki, CloudWatch, a managed platform's log view) can alert on
   `"level": "ERROR"`. Operators who want Sentry-style grouping can ship the
   JSON logs to one.
3. **Worker health by heartbeat.** Beat sends a `workers.heartbeat` task to
   each queue (`ingest`, `default`, `analysis`) every minute; the worker that
   runs it writes the time to Redis. `GET /api/v1/admin/workers` reports each
   queue as `ok`, `stale` (older than three minutes) or `missing`, with
   ingestion run counts; the metric exposes the age. This tests the whole path
   (beat, broker, worker, Redis) instead of a process being alive.
4. **Connection pool settings are explicit** (`DB_POOL_SIZE`,
   `DB_MAX_OVERFLOW`, `DB_POOL_TIMEOUT_SECONDS`, `DB_POOL_RECYCLE_SECONDS`) so
   operators can size them against PostgreSQL's `max_connections`.
5. **Production rules in `Settings`.** With `ENVIRONMENT=production` the
   settings refuse `LOG_LEVEL=DEBUG`, a Redis URL without a password, a
   `postgres` or empty database user, localhost CORS origins and metrics
   without a token. `python -m worldnexus.configcheck [--connect]` runs the
   same validation (and reaches PostgreSQL and Redis) and prints variable names
   and rules, never values. The migrate job runs it first.
6. **One host, Docker Compose (`docker-compose.prod.yml`).** The same
   services as development plus a one-shot `migrate` job:
   - **Caddy** (new process in production only) serves the static web build,
     proxies `/api/*` to the API, obtains and renews Let's Encrypt
     certificates for `DOMAIN` (local CA for `localhost`), redirects HTTP to
     HTTPS and sets HSTS, CSP and the other security headers. Chosen over
     nginx + certbot because certificate issuance and renewal are built in,
     which removes a cron job and a failure mode. Its admin API is off.
   - **Images** (`infra/docker/*.prod.Dockerfile`): multi-stage, dependencies
     from the lockfiles, no dev tools, an unprivileged user (uid 10001),
     `HEALTHCHECK`s, read-only root filesystems, all capabilities dropped,
     `no-new-privileges`. Caddy binds 80/443 through the container's
     `net.ipv4.ip_unprivileged_port_start` sysctl instead of a capability.
   - **Networks:** only Caddy publishes ports. Caddy and the API share `edge`;
     the API, workers, PostgreSQL and Redis share `backend`. Uvicorn trusts
     `X-Forwarded-*` only from the `edge` subnet (`FORWARDED_ALLOW_IPS`,
     WN-SEC-09).
   - **Database roles** (WN-SEC-06): the image's superuser is used only for
     first-time setup, backups and restores. `worldnexus_migrator` owns the
     schema and is used only by the migrate job; `worldnexus_app` has
     `SELECT/INSERT/UPDATE/DELETE` on tables (by default privileges) and no
     DDL. Neither is a superuser or can create roles or databases. Extensions
     that need superuser rights (`postgis`, `pg_trgm`) are created at setup.
   - **Redis** requires a password (WN-SEC-08), uses AOF persistence and
     `noeviction` (it is the Celery broker; evicting messages would lose tasks).
   - **Secrets** live in two files: `.env.production` (stack passwords, read by
     compose only) and `.env.app` (application settings, given to the backend
     containers), so the database superuser and migrator passwords never reach
     the API or workers.
7. **Managed hosting** runs the same two images (API image with different
   commands for workers, beat and migrate; Caddy image optional when the
   platform terminates TLS) against managed PostgreSQL with PostGIS and managed
   Redis; the guide lists what to set.
8. **Performance changes are measured, not assumed.** `tests/perf/benchmark.py`
   seeds 200,000 labelled synthetic events into a separate database and times
   13 read endpoints. Results and decisions are in
   [docs/deployment/performance.md](../deployment/performance.md): trigram GIN
   indexes for `?q=` search (migration 0013), plain-column globe point queries,
   no payload loading for provenance, and separate `react` and `vendor`
   chunks in the web build. **No Redis response cache was added:** every
   measured endpoint answered in under 90 ms at that size, so a cache would add
   invalidation and staleness without a measured need. The benchmark is the
   tool to revisit that.

## Consequences

- One new runtime dependency (`prometheus-client`) and one new production
  process (Caddy). No new data store.
- Operators must keep `.env.production` and `.env.app` secret and back up the
  database (`scripts/backup.sh`) and Caddy's `/data` volume.
- Migrations must stay compatible with the previous release for a rollback by
  image tag to work without a database restore (documented in operations.md).
- Single-host compose does not scale horizontally; managed hosting or a
  container orchestrator is the next step, with the same images.

## Alternatives considered

- **nginx + certbot:** more widespread, but certificate renewal is a separate
  moving part. Caddy's configuration is also shorter to review.
- **OpenTelemetry:** richer (traces), but needs a collector and more
  dependencies; Prometheus metrics plus request-ID-correlated JSON logs cover
  the requested signals today. Can be added later behind the same middleware.
- **Sentry SDK:** sends error context to a third party by default; logs plus a
  counter keep data on the host.
- **Redis caching of aggregates:** rejected for now on measurements (above).
