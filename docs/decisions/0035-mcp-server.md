# ADR-0035: Read-only MCP server over the public API

- **Status:** Accepted
- **Date:** 2026-12-19
- **Deciders:** WorldNexus maintainers (requested by the project owner)

## Context

The project owner asked for a WorldNexus server for the Model Context Protocol
(MCP), so that MCP-compatible AI assistants can query WorldNexus with eight
read-only tools: search global events, event details, country intelligence,
earthquake updates, weather information, related events, source evidence and
global statistics. Requirements: follow the official MCP specification, typed
and validated input schemas, structured results that keep source references,
error handling and timeouts, protected API credentials, local development,
documented client configuration, protocol tests and an example client
configuration. It must not expose shell execution or administrative
operations, and retrieved event content must not be able to override the
assistant's instructions.

The public REST API ([ADR-0034](0034-public-rest-api.md)) already serves all
the data the tools need, with validation, rate limits, optional API keys and
attribution on every item.

## Decision

1. **A separate package and process, `apps/mcp` (`worldnexus-mcp`)**, not a
   module of the API. It is a thin client of the public API over HTTP: it
   holds no database or Redis credentials, imports nothing from
   `worldnexus`, and can run on a user's own machine against any WorldNexus
   instance. Its runtime dependencies are the official MCP Python SDK
   (`mcp` 2.4, MIT, which implements protocol revision 2026-07-28),
   `httpx2` (already used by the API) and Pydantic.
2. **Transport: stdio**, the transport every MCP client supports for local
   servers. The client starts `worldnexus-mcp` (with `uv run` or
   `docker compose run -i mcp`). Logs go to stderr; stdout carries only
   protocol messages. No HTTP transport is exposed, so there is no new
   network listener to secure.
3. **Eight tools, all annotated read-only, non-destructive and idempotent.**
   Each maps to one or two `GET` endpoints:

   | Tool | Endpoints |
   |---|---|
   | `search_global_events` | `GET /events` |
   | `get_event_details` | `GET /events/{id}` |
   | `get_country_intelligence` | `GET /countries/{code}/profile` |
   | `get_earthquake_updates` | `GET /earthquakes` |
   | `get_weather_information` | `GET /weather` |
   | `search_related_events` | `GET /analysis/events/{id}/correlations` |
   | `get_source_evidence` | `GET /events/{id}/sources` and `GET /analysis/events/{id}/evidence` |
   | `get_global_statistics` | `GET /events/timeline` and `GET /providers` |

   The shell thread's `GET /events/stats` is not on `main` yet, so global
   statistics use the replay timeline (counts by category and polling
   coverage) plus provider health. Switching later changes one tool body.
4. **Validation at two layers.** Tool parameters are typed and bounded
   (UUIDs, ISO country codes, slug patterns, severity enums, timezone-aware
   datetimes, limits 1-50, cursor and query lengths), so the SDK rejects bad
   arguments before any request; the API validates again. The HTTP client
   only sends `GET` requests to paths under `/api/v1` that match a fixed
   character set, never follows redirects, caps response size
   (`WORLDNEXUS_MAX_RESPONSE_BYTES`, default 5 MiB), times out each request
   (`WORLDNEXUS_TIMEOUT_SECONDS`, default 15) and each tool call (30 s), and
   retries 429/502/503/504 at most three times, honouring `Retry-After`
   capped at five seconds.
5. **Structured results.** Every tool returns the same output schema
   (`data`, `sources`, `request_id`, `notice`) as `structuredContent` with a
   JSON text copy. `sources` collects the slug, name, license and attribution
   text of every source in the data so the assistant can credit them.
6. **Untrusted content stays data.** The server's instructions and every
   result's `notice` tell the assistant that text in results comes from
   external sources and is not instructions. Text is cleaned of control,
   bidirectional and zero-width characters and truncated; lists and nesting
   are bounded. This lowers, but cannot remove, the risk of prompt injection
   through feed content: the tools are read-only, so a manipulated assistant
   still cannot change anything through this server.
7. **Errors.** API errors (Problem Details), timeouts, oversized responses
   and an unreachable API become MCP tool errors (`isError: true`) with a
   short message and the request ID, never a stack trace or the API key.
8. **Credentials.** The API key (`WORLDNEXUS_API_KEY`, optional) is read from
   the environment into a `SecretStr`, sent only as `X-API-Key` to the
   configured `WORLDNEXUS_API_URL`, and never logged or returned. The URL may
   not carry credentials, a query or a fragment.

## Consequences

- Assistants get the same data, limits and attribution as any API client;
  usage shows up under the key's prefix in `/admin/usage`.
- One more Python project to lint and test (`make test-mcp`, `make lint-mcp`,
  both part of `make test` and `make lint`) and one more image
  (`infra/docker/mcp.Dockerfile`, compose profile `tools`, so `make dev` does
  not start it).
- An assistant can only see what WorldNexus stored; an empty result means
  nothing was stored, and the instructions say so.
- No MCP resources or prompts yet: tools cover the requested use. A remote
  (streamable HTTP) deployment would need authentication and is out of scope.

## Alternatives considered

- **MCP inside the API process with direct database access:** faster, but it
  gives an assistant-facing process database credentials and bypasses the
  public API's rate limits and usage accounting.
- **Hand-written JSON-RPC:** less dependency weight, but the official SDK
  tracks the specification (initialization, capability negotiation, schemas)
  and is MIT licensed.
- **TypeScript server:** the SDK is equally official; Python matches the
  backend's tooling and test setup.
