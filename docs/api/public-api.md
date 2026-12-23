# WorldNexus public REST API

How to use the WorldNexus HTTP API from your own code. Design decisions:
[ADR-0016](../decisions/0016-api-foundation-conventions.md) (conventions),
[ADR-0029](../decisions/0029-globe-rendering-and-events-read-api.md) (events read API),
[ADR-0034](../decisions/0034-public-rest-api.md) (public API).

The interactive reference is served by every instance at `/api/v1/docs`
(Swagger UI) and `/api/v1/redoc`; the machine-readable document is
`/api/v1/openapi.json` (`make openapi`). AI assistants can use the API
through the read-only [MCP server](mcp.md); for scripts and apps there are
Python and TypeScript SDKs and a CLI ([quick start](sdks.md)).

## Basics

- **Base URL:** `https://<your-instance>/api/v1` (local: `http://localhost:8000/api/v1`).
- **Data:** WorldNexus serves only what it stored from connected sources. If a
  source is not connected, its data is absent, never invented.
- **Success:** `{"data": ..., "meta": {"request_id": "..."}}`.
- **Errors:** [RFC 9457](https://www.rfc-editor.org/rfc/rfc9457) Problem Details
  (`application/problem+json`) with a stable `code` and the `request_id`:

  ```json
  {"title": "Too Many Requests", "status": 429, "code": "rate_limited",
   "detail": "Rate limit of 120 requests a minute exceeded; retry in 17 seconds.",
   "instance": "/api/v1/events", "request_id": "6f0c..."}
  ```

  Validation errors (`422`, `validation_error`) list each bad field in `errors`.
  Request bodies larger than `MAX_REQUEST_BODY_BYTES` (default 1 MiB) get
  `413 content_too_large`. When the database or Redis cannot be reached the
  answer is `503` with `database_unavailable` or `cache_unavailable` and a
  `Retry-After` header (seconds); retry later.
- **Request IDs:** every response has `X-Request-ID`. Send your own (letters,
  digits, `.`, `_`, `-`, at most 128 characters) to correlate logs.
- **Times** are ISO 8601 with an offset, in UTC. **Coordinates** are WGS 84;
  GeoJSON uses `[lon, lat]`.

## Endpoints

| Endpoint | What it returns |
|---|---|
| `GET /events` | Events, newest first by occurrence time, with filters and cursor pages |
| `GET /events/{id}` | One event with locations, evidence and every source record |
| `GET /events/{id}/sources` | The source records and evidence behind one event, with attribution |
| `GET /events/points` | Globe points as a GeoJSON FeatureCollection (the "globe events" feed) |
| `GET /live/aurora`, `/live/station`, `/live/weather` | The globe's live layers with their `status` (`available`, `waiting`, `disabled`) and credit |
| `GET /events/timeline` | Event counts per time bucket, with source coverage |
| `GET /events/export` | Filtered events as CSV (at most 10,000 rows) |
| `GET /events/categories` | The event taxonomy |
| `GET /earthquakes` | Earthquake events with magnitude, depth, review status and alerts |
| `GET /weather` | Weather events with daily values; Open-Meteo items are forecasts |
| `GET /news` | Events reported by news and news-aggregator sources, linking to each report |
| `GET /headlines` | News headlines by topic, country and words, newest first, each linking to its outlet and saying why it is listed (unchecked, not events) |
| `GET /headlines/stats` | Headlines, outlets, countries mentioned most and headlines over time |
| `GET /countries` | ISO 3166-1 countries |
| `GET /countries/{code}` | One country (alpha-2 or alpha-3) |
| `GET /countries/{code}/profile` | A country's intelligence profile from stored events |
| `GET /countries/activity` | Countries with recent events |
| `GET /providers` | Registered data sources (providers) with attribution, terms, configuration and health |
| `GET /stream/events` | Newly stored events as server-sent events |
| `GET /analysis/...`, `POST /analysis/ask` | Intelligence briefing (`/analysis/briefing`), evidence, correlations, impact graph, grounded Q&A |
| `GET /scenarios/...`, `POST /scenarios/run` | Hypothetical scenario models (never forecasts) |
| `GET /risk/countries/{code}`, `GET /risk/overview` | Descriptive risk indicators per country and category (`window_days` 7 or 30; never forecasts, [risk-intelligence.md](../architecture/risk-intelligence.md)) |

Names used in the WorldNexus playbook map to these paths: "globe events" is
`/events/points`, "sources" is `/providers`, "related events" is
`/events/{id}/related` and "overview statistics" is `/events/stats` (both
added with the dashboard and explorer).

## Filtering and search

The event lists (`/events`, `/events/points`, `/earthquakes`, `/weather`,
`/news`, `/events/timeline`, `/events/export`) accept:

| Parameter | Meaning |
|---|---|
| `q` | Words in the title or description (2 to 200 characters) |
| `category` | Category or subcategory slug; repeat for several (`/events/categories`) |
| `country` | ISO alpha-2 code; repeat for several |
| `severity` | `unknown`, `minor`, `moderate`, `severe`, `extreme`; repeat for several |
| `source` | Source slug; repeat for several |
| `start`, `end` | Occurred at or after `start` and before `end` |
| `first_seen_after` | `/events` only: first stored by WorldNexus after this time, whenever the event occurred. Use it to ask what is new since your last request; sources report late and some date events by day only |
| `bbox` | `min_lon,min_lat,max_lon,max_lat` |
| `min_magnitude` | `/earthquakes` only: lowest magnitude |

Values of one parameter are alternatives; different parameters must all match.

## Pagination

Lists return `page.next_cursor`. Pass it back as `cursor` with the same filters
until it is `null`. `limit` is 1 to 200 (default 50); `sort` is `newest` or
`oldest`. Cursors are opaque; do not build them yourself.

```bash
curl -s "http://localhost:8000/api/v1/earthquakes?min_magnitude=5&limit=20"
curl -s "http://localhost:8000/api/v1/earthquakes?min_magnitude=5&limit=20&cursor=MjAy..."
```

## Event stream

`GET /stream/events` is a [server-sent events](https://html.spec.whatwg.org/multipage/server-sent-events.html)
stream of events WorldNexus stores from now on. Filters: `category`,
`country`, `severity`, `source`. `since` (at most 24 hours ago) also sends
events stored after that time.

```
retry: 5000

event: event
id: MjAyNi0xMi0xOVQxMTowMDowMCswMDowMHwwMTkz...
data: {"id":"0193...","title":"M 5.2 - 10 km E of ...","category":{...},...}

: no new events
```

Each `data` is an event summary (the same shape as `/events` items). The
server closes the stream after `STREAM_MAX_SECONDS` (default 15 minutes);
reconnect with the last `id` in `Last-Event-ID` (browsers' `EventSource` does
this for you). Delivery is at least once: de-duplicate by event `id`. A 503
`stream_busy` means the instance's stream limit is reached; retry later.

```js
const stream = new EventSource("/api/v1/stream/events?category=earthquake");
stream.addEventListener("event", (e) => console.log(JSON.parse(e.data).title));
```

## Rate limits and API keys

Every route except health is rate limited per minute: per client IP without a
key (`PUBLIC_API_RATE_LIMIT_PER_MINUTE`, default 120) and per key with one
(`API_KEY_RATE_LIMIT_PER_MINUTE`, default 600, or a limit set on the key).
Each response says where you stand:

```
RateLimit-Limit: 120
RateLimit-Remaining: 87
RateLimit-Reset: 23
```

A `429` adds `Retry-After` (seconds). Back off until then. The AI analyst and
saved scenarios have their own, stricter limits.

An API key is optional. Ask the instance operator for one; send it as
`X-API-Key`:

```bash
curl -s -H "X-API-Key: $WORLDNEXUS_API_KEY" http://localhost:8000/api/v1/events
```

An invalid or revoked key gets `401 invalid_api_key` and still counts against
the anonymous limit of the address it came from. Keep keys out of
source code and browser bundles.

### For operators

```bash
make apikey ARGS='create "Research dashboard"'          # prints the key once
make apikey ARGS='create "Bulk export" --rate-limit 3000'
make apikey ARGS=list                                    # never shows keys
make apikey ARGS="revoke abcd1234ef"                     # by prefix
```

Only a SHA-256 hash of each key is stored. Usage per day, client and route is
at `GET /api/v1/admin/usage?days=7` with `Authorization: Bearer $ADMIN_API_TOKEN`
(the admin API answers 404 while `ADMIN_API_TOKEN` is unset). No IP addresses
are stored in usage counters or logs.

## Attribution

Every event names its `source` with `license`, `attribution`, homepage and
terms; list pages also list the sources of their items. **Show the
`attribution` text with any data you display or redistribute**, and follow
each source's terms (some, such as the free Open-Meteo API, are
non-commercial). Source documentation lives in
[docs/data-sources/](../data-sources/).

## Privacy

The public API exposes no user accounts, emails or IP addresses. Request logs
record method, path, route, status, duration, request ID and the client label
(`anonymous` or the key's prefix), never query strings or addresses.

## Versioning

`/api/v1` changes only additively: new endpoints, optional parameters and
response fields may appear, so ignore fields you do not know. Removing or
changing the meaning of anything means `/api/v2`, served alongside v1 for at
least one minor release and announced in the changelog.
