# Configuration

WorldNexus reads all configuration from environment variables
([ADR-0011](decisions/0011-configuration-and-secrets.md)). The complete,
commented list is [`.env.example`](../.env.example); a test fails if a
setting is missing from it, so it is always current. This page explains which
ones you are likely to change and why.

| File | Used for |
|---|---|
| `.env` (from `.env.example`) | Local development with `make dev` |
| `.env.production` and `.env.app` | Production with `docker-compose.prod.yml` ([deployment](deployment/README.md)) |

None of these files is committed; only the `*.example` files are. Values are
validated at startup: a wrong type, an out-of-range number or an unsafe
production setting stops the process with a message naming the variable.
`python -m worldnexus.configcheck` runs the same check on demand.

## First run (required)

`./setup.sh` creates `.env` and sets these for you. By hand:

| Variable | What to do |
|---|---|
| `POSTGRES_PASSWORD` | Pick your own local password (letters, digits, `-`, `_`, `.`: it goes into a URL) |
| `DATABASE_URL` | Put the same password in it. Compose sets its own URL inside containers; this one is for tools you run on your machine |

Everything else has a working default.

## Ports

`POSTGRES_PORT`, `REDIS_PORT`, `API_PORT` and `WEB_PORT` are the host ports,
bound to `127.0.0.1` only. Change them if something else already uses 5432,
6379, 8000 or 5173. If you change `WEB_PORT`, change `CORS_ALLOW_ORIGINS` to
match.

## Getting data: providers

Every data provider is **off** until enabled; `./setup.sh` enables the ones that
need no key when it creates `.env` (not with `--no-data`). Read the source's terms in
[docs/data-sources](data-sources/README.md) first.

| Variable | Source | Notes |
|---|---|---|
| `PROVIDER_GDELT_EVENTS_ENABLED=true` | GDELT 2.0 Event Database | Every 15 minutes, no key; `PROVIDER_GDELT_EVENTS_TRANSLINGUAL=true` adds events coded from non-English news (65 languages); `PROVIDER_GDELT_EVENTS_HEADLINES=false` and `PROVIDER_GDELT_EVENTS_VIDEO_LINKS=false` stop reading article headlines and videos (both off saves 3 to 6 MB every 15 minutes) |
| `PROVIDER_USGS_EARTHQUAKES_ENABLED=true` | USGS earthquake feeds | Every 5 minutes, no key; `PROVIDER_USGS_EARTHQUAKES_FEED` picks the feed |
| `PROVIDER_GDELT_ARTICLES_ENABLED=true` | GDELT news headlines | Every 15 minutes, no key, 3 to 6 MB a run; fills the seven domain pages; `PROVIDER_GDELT_ARTICLES_RETENTION_DAYS` says how long headlines are kept |
| `PROVIDER_CISA_KEV_ENABLED=true` | CISA Known Exploited Vulnerabilities | Every 6 hours, no key; `PROVIDER_CISA_KEV_MAX_AGE_DAYS` says how far back |
| `PROVIDER_GDACS_ALERTS_ENABLED=true` | GDACS disaster alerts | Every 10 minutes, no key |
| `PROVIDER_NWS_ALERTS_ENABLED=true` | US National Weather Service alerts | Every 5 minutes, no key; `PROVIDER_NWS_ALERTS_INCLUDE_SEVERE=true` adds the alerts below "Extreme" |
| `PROVIDER_NVD_CVES_ENABLED=true` | Critical vulnerabilities from the NVD | Every 2 hours, no key; `PROVIDER_NVD_CVES_LOOKBACK_DAYS` says how many days each run reads |
| `PROVIDER_OPEN_METEO_ENABLED=true` | Open-Meteo forecasts | Hourly, no key, **non-commercial use only**; `PROVIDER_OPEN_METEO_LOCATIONS` picks places |
| `PROVIDER_NOAA_AURORA_ENABLED=true` | NOAA aurora forecast | Live layer on the globe, every 10 minutes, no key |
| `PROVIDER_NASA_ISS_ENABLED=true` | NASA space station path | Live layer on the globe, every 6 hours, no key |
| `PROVIDER_OPEN_METEO_CURRENT_ENABLED=true` | Weather in 42 large cities | Live layer on the globe, every 30 minutes, no key, **non-commercial use only** |

Each provider also accepts `PROVIDER_<SLUG>_TIMEOUT_SECONDS`, `_MAX_RETRIES`,
`_RATE_LIMITS` and `_POLL_INTERVAL_SECONDS`. After changing them, restart the
background services: `docker compose up -d api worker beat`. To fetch right away:
`make ingest SOURCE=gdelt-events` (event sources only; live layers fill within a
minute or two by themselves).

## Plugins

Plugins add providers, classifiers and map layers ([plugins](plugins/README.md)).
An installed plugin stays off until listed:

| Variable | Default | What it does |
|---|---|---|
| `PLUGINS_ENABLED` | empty | Comma-separated ids of installed plugins to load |
| `PLUGIN_<ID>_*` | per plugin | The plugin's own settings, documented in its README |

Check the result on `GET /api/v1/plugins`.

## Optional language model

The intelligence pipeline and the AI analyst work without any model. To add
one:

| Variable | Value |
|---|---|
| `ANALYSIS_LLM_PROVIDER` | `anthropic`, or `openai-compatible` for any `/v1/chat/completions` server (including local ones) |
| `ANALYSIS_LLM_MODEL` | The provider's model name |
| `ANALYSIS_LLM_API_KEY` | The key, if the provider needs one (backend only, never logged) |
| `ANALYSIS_LLM_BASE_URL` | Required for `openai-compatible` |
| `ANALYSIS_LLM_ANALYST`, `ANALYSIS_LLM_SUMMARIES`, `ANALYSIS_LLM_EXTRACTION`, `ANALYSIS_LLM_TRANSLATE` | Turn on each use separately; each one costs tokens |

Model answers must cite stored passages, or WorldNexus shows the passages
instead ([ai-analyst.md](architecture/ai-analyst.md)).

## Public API, limits and keys

| Variable | Default | Meaning |
|---|---|---|
| `PUBLIC_API_RATE_LIMIT_PER_MINUTE` | 120 | Requests per minute per IP without a key (0 = off) |
| `API_KEY_RATE_LIMIT_PER_MINUTE` | 600 | Per API key (`make apikey ARGS="create NAME"`) |
| `ANALYST_RATE_LIMIT_PER_MINUTE` | 20 | AI analyst questions per IP |
| `SCENARIO_RATE_LIMIT_PER_MINUTE` | 20 | Saved scenarios per IP |
| `STREAM_*` | | Event stream polling, duration and connection cap |
| `MAX_REQUEST_BODY_BYTES` | 1 MiB | Larger bodies get 413 |
| `CORS_ALLOW_ORIGINS` | the dev web origin | Browser origins allowed to call the API |

## Operations

| Variable | Meaning |
|---|---|
| `ADMIN_API_TOKEN` | Enables `/api/v1/admin/*` (pipeline, usage, workers) with `Authorization: Bearer` |
| `METRICS_ENABLED`, `METRICS_TOKEN` | Prometheus `/metrics` ([observability.md](deployment/observability.md)) |
| `DB_POOL_*` | API connection pool ([performance.md](deployment/performance.md)) |
| `ANALYSIS_PIPELINE_*` | Pipeline schedule, batch size and retry limit |
| `LOG_LEVEL` | `INFO` by default; `DEBUG` is refused in production |

## Frontend

The web app needs no configuration: it calls the API on its own origin under
`/api` (the Vite dev server and Caddy both proxy it). Only `VITE_*` variables
would reach the browser bundle, and none are used, so no secret can leak into
it.
