# Deploying WorldNexus

WorldNexus ships two production images and a Docker Compose file for one host
([ADR-0037](../decisions/0037-production-deployment-and-observability.md)).

| Guide | For |
|---|---|
| [vps.md](vps.md) | A single Linux server (VPS or bare metal) with Docker Compose |
| [managed-hosting.md](managed-hosting.md) | Container platforms with managed PostgreSQL and Redis |
| [operations.md](operations.md) | Migrations, backups, restore, upgrades, rollback, health checks |
| [observability.md](observability.md) | Logs, metrics, alerts, worker and provider health |
| [performance.md](performance.md) | Benchmark, measured results and tuning |

## What runs

```
internet ──80/443──> caddy ──/api/*──> api ──┐
                       │ (static web app)    ├── db (PostgreSQL + PostGIS)
                       edge network          ├── redis (password)
                                worker ──────┤
                       analysis-worker ──────┤
                                  beat ──────┘   backend network
                    migrate (one-shot, before the rest)
```

| Service | Image | Role |
|---|---|---|
| `caddy` | `worldnexus/web` | HTTPS (Let's Encrypt), security headers, static web app, proxy for `/api/*` only |
| `api` | `worldnexus/api` | FastAPI behind Uvicorn, as `worldnexus_app` |
| `worker` | `worldnexus/api` | Celery: `ingest` and `default` queues |
| `analysis-worker` | `worldnexus/api` | Celery: `analysis` queue |
| `beat` | `worldnexus/api` | Schedules provider polls, the pipeline and heartbeats (exactly one) |
| `migrate` | `worldnexus/api` | Checks configuration, then `alembic upgrade head` as `worldnexus_migrator` |
| `db` | `imresamu/postgis:18-3.6-trixie` | PostgreSQL 18 + PostGIS 3.6 (multi-arch) |
| `redis` | `redis:8.12-alpine` | Broker, rate limits, provider health, heartbeats |

Only Caddy publishes ports. Every backend container runs as uid 10001 with a
read-only root filesystem, no Linux capabilities and `no-new-privileges`.

## Configuration

Two files, both created from committed examples and never committed themselves:

| File | Read by | Holds |
|---|---|---|
| `.env.production` | Docker Compose (`--env-file`) | `DOMAIN`, image tag, database and Redis passwords |
| `.env.app` | the backend containers | application settings: providers, model, tokens, limits |

They are separate so the PostgreSQL superuser and migrator passwords never
enter the API or worker containers. Generate passwords with
`openssl rand -hex 32` (hex is safe inside connection URLs).

`ENVIRONMENT=production` turns on startup checks. The API, workers and the
migrate job refuse to start if any of these hold, and say which:

- `LOG_LEVEL=DEBUG`
- `REDIS_URL` has no password
- `DATABASE_URL` uses `postgres` or no user
- `CORS_ALLOW_ORIGINS` lists a localhost origin
- metrics are enabled without `METRICS_TOKEN`

Run the same checks yourself at any time:

```bash
docker compose -f docker-compose.prod.yml --env-file .env.production \
  run --rm --no-deps migrate python -m worldnexus.configcheck --connect
```

The output names variables and rules, never values.

## What is public

| Path | Public | Notes |
|---|---|---|
| `/`, `/assets/*`, app routes | Yes | Static files; the SPA falls back to `index.html` |
| `/api/v1/*` | Yes | Public API with rate limits ([public-api.md](../api/public-api.md)); docs at `/api/v1/docs` |
| `/api/v1/admin/*` | Token | 404 unless `ADMIN_API_TOKEN` is set; then `Authorization: Bearer` |
| `/metrics` | No | Caddy answers 404; Prometheus scrapes `api:8000/metrics` with `METRICS_TOKEN` |

No debug mode, reload or profiler exists in the production image.

## Production checklist

- [ ] DNS `A`/`AAAA` record for `DOMAIN` points at the host; ports 80 and 443 open
- [ ] `.env.production` and `.env.app` filled in, mode `600`, not in git
- [ ] `configcheck --connect` passes
- [ ] Only the data providers whose terms you accept are enabled ([data-sources](../data-sources/))
- [ ] `scripts/backup.sh` scheduled and copied off the host; one restore tested
- [ ] Monitoring scrapes `/metrics` and alerts as in [observability.md](observability.md)
- [ ] GitHub private vulnerability reporting enabled for the repository (audit WN-SEC-14)
