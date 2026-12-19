# Observability

## Logs

Every process logs one JSON object per line to stdout (`docker compose logs`,
or the platform's log view). Fields: `timestamp` (UTC), `level`, `logger`,
`message`, and for requests `request_id`, `method`, `path`, `route`, `client`
(an API key label or `anonymous`, never an IP or key), `status`,
`duration_ms`. Query strings, tokens and passwords are never logged; the HTTP
client's loggers are capped at `WARNING` because they print URLs.

Every response carries `X-Request-ID`, and every error body has the same
`request_id`, so a user's error report leads to the exact log line.

Compose keeps 5 × 10 MB of logs per container (`json-file` rotation). Ship them
elsewhere (Loki, Vector, CloudWatch, ...) to keep more.

**Error tracking:** unhandled exceptions are logged at `ERROR` with their
traceback and request ID, returned to the client as a Problem Details 500
without internals, and counted in `worldnexus_unhandled_errors_total`. Alert on
either. No third-party error service is built in (ADR-0037).

## Metrics

The API serves Prometheus metrics at `GET /metrics` on port 8000:

- Not routed by Caddy; reachable on the `backend` network (or the platform's
  private network).
- Requires `Authorization: Bearer $METRICS_TOKEN` when the token is set, which
  production enforces. `METRICS_ENABLED=false` turns the endpoint off (404).
- Not part of the OpenAPI document; scrapes are not counted as API usage.

| Metric | Type | Labels | Signal |
|---|---|---|---|
| `worldnexus_http_requests_total` | counter | `method`, `route`, `status` | Traffic and error rate per route template |
| `worldnexus_http_request_duration_seconds` | histogram | `method`, `route` | API latency (5 ms to 10 s buckets) |
| `worldnexus_unhandled_errors_total` | counter | `exception` | Bugs reaching the error handler |
| `worldnexus_provider_status` | gauge | `provider`, `status` | 1 for the provider's current status (`healthy`, `degraded`, `down`, `rate_limited`, `disabled`, ...) |
| `worldnexus_provider_last_success_timestamp_seconds` | gauge | `provider` | Time of the last successful fetch |
| `worldnexus_ingestion_runs_last_24h` | gauge | `provider`, `status` | Ingestion runs by outcome over 24 hours |
| `worldnexus_analysis_jobs` | gauge | `status` | Pipeline jobs by status (`pending`, `running`, `failed`, `dead`, ...) |
| `worldnexus_db_pool_connections` | gauge | `state` | This API process's pool: size, checked out, overflow, checked in |
| `worldnexus_worker_heartbeat_age_seconds` | gauge | `queue` | Seconds since a worker on each queue ran the heartbeat |
| `worldnexus_metrics_source_up` | gauge | `source` | 0 when the database or Redis could not be read for this scrape |

Gauges are computed when scraped, from the same queries the API's own status
endpoints use. Counters and the histogram are kept in memory per process, so
run one Uvicorn process per container (the default, `WEB_CONCURRENCY=1`) and
scrape each container; Prometheus sums them.

### Scrape configuration

On the compose host, attach Prometheus to the `worldnexus-prod_backend`
network (or run Grafana Alloy there) and scrape:

```yaml
scrape_configs:
  - job_name: worldnexus-api
    metrics_path: /metrics
    authorization:
      type: Bearer
      credentials_file: /etc/prometheus/worldnexus-metrics-token
    static_configs:
      - targets: ["api:8000"]
```

### Suggested alerts

```yaml
groups:
  - name: worldnexus
    rules:
      - alert: WorldNexusApiErrors
        expr: sum(rate(worldnexus_http_requests_total{status=~"5.."}[5m])) / sum(rate(worldnexus_http_requests_total[5m])) > 0.05
        for: 10m
      - alert: WorldNexusApiSlow
        expr: histogram_quantile(0.95, sum by (le) (rate(worldnexus_http_request_duration_seconds_bucket[5m]))) > 1
        for: 15m
      - alert: WorldNexusWorkerStale
        expr: worldnexus_worker_heartbeat_age_seconds > 300
        for: 5m
      - alert: WorldNexusProviderDown
        expr: worldnexus_provider_status{status="down"} == 1
        for: 30m
      - alert: WorldNexusDeadJobs
        expr: worldnexus_analysis_jobs{status="dead"} > 0
        for: 1h
      - alert: WorldNexusDependencyUnreadable
        expr: worldnexus_metrics_source_up == 0
        for: 5m
      - alert: WorldNexusPoolOverflowing  # raise DB_POOL_SIZE or add API containers
        expr: worldnexus_db_pool_connections{state="overflow"} > 0
        for: 15m
```

Thresholds are starting points; tune them to your traffic.

## Worker and provider health without Prometheus

- `GET /api/v1/admin/workers` (admin token): each queue `ok`, `stale` or
  `missing`, plus ingestion runs per provider and status over 24 hours.
- `GET /api/v1/providers`: provider status, budgets and last error (public).
- `GET /api/v1/admin/pipeline`: analysis job counts, failures and lag.
- `make analyze ARGS=status` / `wn run --rm migrate python -m worldnexus.analyze status`.

## Database

PostgreSQL logs statements slower than `POSTGRES_SLOW_QUERY_MS` (default
500 ms) to the `db` container's log. To profile the API's queries, see the
benchmark in [performance.md](performance.md).
