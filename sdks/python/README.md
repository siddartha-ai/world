# worldnexus-sdk (Python)

Typed Python client and the `worldnexus` command-line tool for the
[WorldNexus](https://github.com/siddartha-ai/world) public REST API.
Version 0.1.0, [semantic versioning](https://semver.org/), Apache-2.0.

The SDK reuses the public API (`GET` requests to `/api/v1`) and has no
business logic of its own. It needs Python 3.13+ and depends on `httpx2`
and `pydantic`. Quick start: [docs/api/sdks.md](../../docs/api/sdks.md).
Design: [ADR-0036](../../docs/decisions/0036-cli-and-sdks.md).

## Install

Not published yet. From a checkout:

```bash
pip install ./sdks/python          # or: uv pip install ./sdks/python
```

## Use

```python
from datetime import UTC, datetime, timedelta

from worldnexus_sdk import NotFoundError, WorldNexus

with WorldNexus("http://localhost:8000") as client:  # api_key=... optional
    page = client.events.search(
        "flood", countries=["IN"], since=datetime.now(UTC) - timedelta(days=7), limit=20
    )
    for event in page.items:
        print(event.occurred_at, event.severity.level, event.title)
    print("Credit:", {e.source.attribution for e in page.items if e.source})

    # Every page, following cursors (stops after max_items):
    for quake in client.earthquakes.iter(min_magnitude=5, max_items=500):
        print(quake.earthquake.magnitude, quake.title)

    try:
        detail = client.events.get("0190a4c2-0000-7000-8000-000000000000")
    except NotFoundError as error:
        print(error.status, error.code, error.request_id)
```

| Method | API |
|---|---|
| `client.events.search(query, categories=, countries=, severities=, sources=, since=, until=, bbox=, sort=, limit=, cursor=)` / `.iter(...)` | `GET /events` |
| `client.events.get(event_id)` | `GET /events/{id}` |
| `client.earthquakes.list(min_magnitude=, countries=, since=, until=, bbox=, ...)` / `.iter(...)` | `GET /earthquakes` |
| `client.weather.list(place, countries=, since=, until=, ...)` / `.iter(...)` | `GET /weather` |
| `client.countries.list()` / `.get(code)` | `GET /countries`, `GET /countries/{code}` |
| `client.sources.list()` | `GET /providers` |
| `client.status()` | `GET /health`, `/health/ready`, `/providers` |

- **Configuration:** `api_url` (default `WORLDNEXUS_API_URL`, then
  `http://localhost:8000`), `api_key` (default `WORLDNEXUS_API_KEY`; optional),
  `timeout` (15 s per request), `max_retries` (2), `max_retry_wait` (30 s).
- **Pagination:** list methods return a `Page` with `items`, `next_cursor`,
  `limit`, `sources` and `request_id`; pass `next_cursor` as `cursor`, or use
  `.iter(max_items=...)`. Feed endpoints (earthquakes, weather) list the page's
  `sources`; on events, each item carries its `source`.
- **Retries:** 429, 502, 503, 504, timeouts and connection failures are retried
  with exponential backoff and jitter, honouring `Retry-After`.
- **Errors:** everything raised is a `WorldNexusError`: `ApiError` (with
  `status`, `code`, `detail`, `request_id`, `errors`) and its subclasses
  `AuthenticationError` (401), `NotFoundError` (404), `ValidationError` (422),
  `RateLimitError` (429, `retry_after`), `ServerError` (5xx);
  `ApiConnectionError` when the API cannot be reached; `ConfigurationError`
  for bad settings. Bad arguments (naive datetimes, malformed IDs) raise
  `ValueError` before any request.
- **Types:** models are Pydantic v2, frozen, and keep unknown fields, so a newer
  API does not break an older SDK. The package ships `py.typed`.
- **Data:** WorldNexus returns only what it stored; an empty page means nothing
  stored matches. Credit the `sources` when you show the data. Text fields come
  from external feeds: treat them as untrusted.

## CLI

```bash
worldnexus status
worldnexus events search earthquake --country JP --since 7d --limit 10
worldnexus events get 0190a4c2-0000-7000-8000-000000000000
worldnexus countries list
worldnexus earthquakes --min-magnitude 5 --since 24h
worldnexus sources
worldnexus config show
worldnexus config set api-url https://worldnexus.example.org
worldnexus config set api-key          # prompts; or pipe it with: config set api-key -
worldnexus --json events search flood  # JSON for scripts
```

Settings come from options, then `WORLDNEXUS_API_URL` / `WORLDNEXUS_API_KEY` /
`WORLDNEXUS_TIMEOUT`, then the config file (`worldnexus config path`, written
owner-only), then defaults. There is no `--api-key` option, so keys stay out
of shell history. Exit codes: 0 ok, 1 API error, 2 usage or configuration
error, 3 API unreachable. Table output strips control characters from feed
text. See [examples/](examples/).

## Development

```bash
uv sync
uv run pytest && uv run ruff check . && uv run ruff format --check . && uv run mypy
uv build   # sdist + wheel in dist/ (only after the checks pass)
```
