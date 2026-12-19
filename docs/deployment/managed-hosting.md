# Deploy on managed hosting

Any platform that runs Docker images, gives you a PostgreSQL database with the
PostGIS extension and a Redis-compatible store, and terminates HTTPS can run
WorldNexus. Examples: Fly.io, Render, Railway, Google Cloud Run + Cloud SQL +
Memorystore, AWS ECS/Fargate + RDS + ElastiCache, Azure Container Apps +
Azure Database for PostgreSQL + Azure Cache for Redis. Check that the
platform offers **PostgreSQL 18** (the schema uses its built-in `uuidv7()`)
with the **PostGIS** and **`pg_trgm`** extensions.

> Platform specifics change often; follow the platform's current documentation
> for the clicks and CLI flags. This page lists what WorldNexus needs.

## Images

Build and push both images to the platform's registry (or GHCR):

```bash
docker build -f infra/docker/api.prod.Dockerfile -t REGISTRY/worldnexus-api:0.1.0 apps/api
docker build -f infra/docker/web.prod.Dockerfile --build-context caddy=infra/caddy \
  -t REGISTRY/worldnexus-web:0.1.0 apps/web
docker push REGISTRY/worldnexus-api:0.1.0 && docker push REGISTRY/worldnexus-web:0.1.0
```

## Services to create

| Service | Image | Command | Public | Instances |
|---|---|---|---|---|
| api | worldnexus-api | default (Uvicorn on port 8000) | via the platform's HTTPS | 1+ |
| worker | worldnexus-api | `celery -A worldnexus.workers.celery_app worker --queues ingest,default --concurrency 2` | No | 1+ |
| analysis-worker | worldnexus-api | `celery -A worldnexus.workers.celery_app worker --queues analysis --concurrency 1` | No | 1 |
| beat | worldnexus-api | `celery -A worldnexus.workers.celery_app beat --schedule /tmp/celerybeat-schedule` | No | **exactly 1** |
| migrate | worldnexus-api | `sh -c "python -m worldnexus.configcheck --connect && alembic upgrade head"` | No | release / pre-deploy job |
| web | worldnexus-web, or any static host | see below | Yes | 1+ |

- Health check for `api`: `GET /api/v1/health` (liveness) and
  `GET /api/v1/health/ready` (database and Redis reachable).
- Run `migrate` as the platform's release or pre-deploy command, so a failed
  migration stops the rollout.
- Uvicorn honours `WEB_CONCURRENCY` (processes per container) and
  `FORWARDED_ALLOW_IPS`; set the latter to the platform's proxy range, or `*`
  only if the container is unreachable except through that proxy.

### The web app

Either run the `worldnexus-web` image (Caddy) with `DOMAIN=:80` behind the
platform's TLS, which needs the API reachable at the host name `api` on port
8000 (edit `reverse_proxy` in the Caddyfile if it is not), or serve the static
build (`pnpm build` in `apps/web`, output `dist/`) from a static host and route
`/api/*` to the API service on the same origin. Keep the security headers from
`infra/caddy/Caddyfile` and the SPA fallback to `index.html`. Do not route
`/metrics`.

## Database

Create the database, then as its admin user run the role script once (the
platform's admin user may not be a true superuser; it must be able to create
roles and the `postgis` and `pg_trgm` extensions):

```bash
psql "$ADMIN_DATABASE_URL" -v db=worldnexus \
  -v migrator_password=... -v app_password=... \
  -f infra/postgres/prod-init/roles.psql
```

Then:

- `migrate` uses `postgresql+psycopg://worldnexus_migrator:...@HOST:5432/worldnexus`
- `api` and the workers use `postgresql+psycopg://worldnexus_app:...@HOST:5432/worldnexus`

If the platform requires TLS to the database, append `?sslmode=require`
(or `verify-full` with its CA) to both URLs.

## Redis

Any Redis 7+ compatible service with a password (`rediss://` for TLS). Use one
database for everything (`/0`). Persistence matters only for queued tasks.
Set the eviction policy to `noeviction` if the platform lets you: Redis is
the Celery broker.

## Environment for api, workers, beat and migrate

| Variable | Value |
|---|---|
| `ENVIRONMENT` | `production` |
| `DATABASE_URL` | app URL (migrate: migrator URL) |
| `REDIS_URL` | `redis://:PASSWORD@HOST:6379/0` or `rediss://...` |
| `METRICS_TOKEN` | 32+ random characters, or `METRICS_ENABLED=false` |
| `ADMIN_API_TOKEN` | optional, 32+ characters |
| `PROVIDER_*_ENABLED` | the sources you want ([providers.md](../providers.md)) |

Everything else is optional; see `.env.example`. Use the platform's secret
store for the URLs and tokens, not plain environment fields, where it has one.

## Metrics

On managed platforms the API is often directly reachable from the internet, so
production requires `METRICS_TOKEN` for `/metrics`. Point the platform's
Prometheus-compatible scraper (or Grafana Agent/Alloy) at
`https://API_HOST/metrics` with `Authorization: Bearer <token>`.
