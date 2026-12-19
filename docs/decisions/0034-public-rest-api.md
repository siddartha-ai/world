# ADR-0034: Public REST API: feeds, event stream, API keys and usage limits

- **Status:** Accepted
- **Date:** 2026-12-19
- **Deciders:** WorldNexus maintainers (requested by the project owner)

## Context

The project owner asked for a stable, documented public API under `/api/v1`
with these endpoints: events (list, one, sources, related), countries (list,
one), earthquakes, weather, news, overview statistics, globe events, sources
and an event stream. The requirements are consistent responses, cursor
pagination, search and filtering, validation, rate limiting, documentation,
error handling, request logging, authentication for protected operations,
versioning, public data attribution, and usage limits and monitoring, all
without exposing private user information.

Most of the read API already exists ([ADR-0016](0016-api-foundation-conventions.md),
[ADR-0029](0029-globe-rendering-and-events-read-api.md)): the `{data, meta}` envelope,
Problem Details errors, request IDs, structured access logs, keyset cursors and
filters, and attribution on every event. The frontend shell thread is adding
`GET /events/{id}/related`, `GET /events/sources` and `GET /events/stats` in
its explorer and dashboard pull requests. This ADR covers what was missing.

## Decision

1. **Resource paths, not duplicates.** New endpoints are added where no
   equivalent exists. Where one does, the public API guide maps the requested
   name to the existing path instead of adding an alias:
   `/globe/events` is `GET /events/points` (GeoJSON), `/sources` is
   `GET /providers` (and the shell thread's `GET /events/sources`), and
   `/statistics/overview` is the shell thread's `GET /events/stats`.
2. **New read endpoints**, in the `events` and `geo` modules:
   - `GET /earthquakes`, `GET /weather`, `GET /news`: the events list narrowed
     to one kind of data, with the same filters, sorting and cursor pages, and
     the source values a client of that kind needs, parsed defensively from the
     event's stored attributes (magnitude, depth and alerts; forecast flag and
     daily values). `GET /earthquakes` takes `min_magnitude`, a lower bound on
     the source's own severity value. `GET /news` lists events whose sources
     are of type `news` or `aggregator` ([ADR-0027](0027-evidence-and-source-verification.md))
     and says that WorldNexus keeps no article text. Every page lists the
     sources of its items for attribution.
   - `GET /events/{id}/sources`: the source records and evidence behind an event.
   - `GET /countries/{code}`: one ISO 3166-1 country (alpha-2 or alpha-3).
3. **`GET /stream/events`: server-sent events**, not WebSockets. A stream of
   new events is one-way, SSE works through ordinary HTTP proxies, browsers
   reconnect on their own and resume with `Last-Event-ID`. The stream follows
   `(first_seen_at, id)` (new index `ix_events_event_first_seen_at_id`) and
   re-reads the last five minutes on every poll for events committed late, so
   delivery is at least once and clients de-duplicate by id. Each poll opens a
   short database session; the server closes a stream after
   `STREAM_MAX_SECONDS` and caps concurrent streams per process at
   `STREAM_MAX_CONNECTIONS` (503 when full). No new process or broker: the
   API process polls PostgreSQL.
4. **Optional API keys** in the `identity` module (`identity_api_key`,
   migration 0012). A key is `wnx_<prefix>_<secret>`; only its SHA-256 hash is
   stored (it has 256 bits of randomness, so a slow password hash adds
   nothing), with a public prefix, an operator-chosen name, an optional
   per-key limit and a revocation time. Keys are created, listed and revoked
   with `python -m worldnexus.apikeys` (`make apikey`); there is no HTTP
   endpoint that issues keys. A key buys a higher rate limit and per-key usage
   reports. Reading stays open without one, because WorldNexus publishes open
   data. An invalid or revoked key is a 401, never a silent fall-back.
5. **Rate limits on every `/api/v1` route except health**, as a router
   dependency: fixed one-minute windows in Redis, per client IP without a key
   (`PUBLIC_API_RATE_LIMIT_PER_MINUTE`, default 120) and per key with one
   (`API_KEY_RATE_LIMIT_PER_MINUTE`, default 600, or the key's own limit).
   Responses carry `RateLimit-Limit`, `RateLimit-Remaining` and
   `RateLimit-Reset`; a 429 adds `Retry-After`. The stricter per-endpoint
   limits for the analyst and saved scenarios stay. If Redis is down the limit
   is skipped and logged, as with the existing limiter.
6. **Protected operations** are the operator routes under `/api/v1/admin`,
   behind `ADMIN_API_TOKEN` (moved from the analysis router to the shared
   `api/admin.py`). Write operations open to the web app (analyst questions,
   saving scenarios) stay anonymous with their own rate limits; user accounts
   remain a Phase 8 decision.
7. **Usage monitoring**: the request middleware counts each request in a Redis
   hash per UTC day by client (`anonymous` or `key:<prefix>`), method and route
   template, and status, kept 40 days; health checks are not counted. Operators
   read it at `GET /api/v1/admin/usage`. The access log gains the route
   template and client label. No IP address is stored or logged; IPs are used
   only in the short-lived rate-limit counter keys.
8. **Versioning policy**: `/api/v1` changes only additively (new endpoints,
   new optional parameters, new response fields). Removing or changing the
   meaning of anything is a new version, `/api/v2`, run alongside v1 for at
   least one minor release. `AppError` gains optional response headers so
   problems can carry `Retry-After`.

## Consequences

- Third parties can use the API anonymously within the IP limit, or ask an
  operator for a key. Usage is visible per key without tracking people.
- The stream adds a polling query per open stream every `STREAM_POLL_SECONDS`
  (default 5), bounded by the connection cap.
- Fixed windows allow up to twice the limit across a minute boundary; good
  enough for abuse protection, not for billing.
- No new runtime dependency or process; one new table and one index.

## Alternatives considered

- **WebSockets** for the stream: two-way and needs more proxy configuration
  for a one-way feed.
- **Redis pub/sub fan-out** from ingestion: lower latency, but a second path
  for event data and lost messages on reconnect; polling the indexed table is
  simpler and resumable.
- **Requiring keys for all reads**: rejected for an open-data project; keys
  are for higher limits and accountability.
- **Aliases for every requested path**: two names for one resource make the
  API harder to learn and to keep consistent.
