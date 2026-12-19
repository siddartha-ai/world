# ADR-0036: Python and TypeScript SDKs and the `worldnexus` CLI

- **Status:** Accepted
- **Date:** 2026-12-19
- **Deciders:** WorldNexus maintainers (requested by the project owner)

## Context

The project owner asked for developer tools: a `worldnexus` command-line tool
(`status`, `events search`, `events get`, `countries list`, `earthquakes`,
`sources`, `config`), a typed Python SDK and an equivalent TypeScript SDK with
authentication, event search and details, countries, weather, earthquakes,
error handling, pagination and retries. Requirements: reuse the public REST API
([ADR-0034](0034-public-rest-api.md)), no duplicated backend logic, type
definitions, unit tests, usage examples, package documentation, semantic
versioning, packages prepared for publishing only after testing, and a
developer quick-start guide.

## Decision

1. **Two packages under `sdks/`**, outside `apps/` because they are libraries
   for other people's code, not WorldNexus processes:
   - `sdks/python`: distribution `worldnexus-sdk`, import `worldnexus_sdk`
     (the backend already owns the `worldnexus` import name), with the CLI as
     its `worldnexus` console script. Python 3.13+, runtime dependencies
     `httpx2` and `pydantic` (both already used by the API).
   - `sdks/typescript`: npm package `worldnexus-sdk`, ESM, Node 20+ and
     browsers, **no runtime dependencies** (global `fetch`, `AbortSignal.timeout`).
   Both names were unclaimed on PyPI and npm on 2026-12-19. Both start at
   0.1.0 and follow semantic versioning; nothing is published yet.
2. **Thin clients of the public API.** Every method is one `GET` (status is
   three). Filtering, search, pagination, severity and attribution all stay in
   the API. The SDKs only validate arguments locally (UUIDs, country codes,
   limits, timezone-aware times) so mistakes fail before a request.
3. **Types come from the API's OpenAPI document.** A shared snapshot,
   `sdks/openapi.json`, is written by `make api-client` next to the web app's;
   a backend test fails when it is stale. The TypeScript types are generated
   from it with `openapi-typescript` (`src/schema.ts`, checked by a test). The
   Python models are hand-written Pydantic models (readable, documented
   fields) and a test checks every declared field and required field against
   the snapshot. Models accept unknown fields, so adding fields to the API is
   not a breaking change for older SDKs.
4. **Same behaviour in both languages:** resource namespaces
   (`events.search/get/iter(ate)`, `earthquakes.list/iter`, `weather.list/iter`,
   `countries.list/get`, `sources.list`, `status()`); pages with items, next
   cursor, limit, sources and request ID, plus iterators that follow cursors
   up to a `max_items` bound; retries on 429/502/503/504, timeouts and
   connection failures with exponential backoff and jitter, honouring
   `Retry-After` up to a cap; errors as one hierarchy (`ApiError` with status,
   code, detail, request ID and validation errors; subclasses for 401, 404, 422,
   429, 5xx; a connection error; a configuration error). Redirects are not
   followed, so an API key is never sent to another host. The Python client
   caps response size.
5. **Authentication:** the optional API key is sent as `X-API-Key`. The Python
   SDK and CLI read `WORLDNEXUS_API_URL` and `WORLDNEXUS_API_KEY`; the
   TypeScript SDK takes options only (no `process.env`, so it runs in browsers).
6. **The CLI** (argparse, no extra dependency) prints tables or `--json`. Feed
   text is stripped of control and bidirectional characters before printing,
   so stored content cannot inject terminal escape sequences. Settings resolve
   from options, environment, then a JSON config file written owner-only
   (`0600`); there is no `--api-key` option, so keys stay out of shell history
   and process lists (`config set api-key` prompts or reads stdin). Exit codes
   distinguish API errors (1), usage errors (2) and unreachable APIs (3).
7. **Checks** run in two compose services (profile `tools`): `make test-sdk`,
   `make lint-sdk`, `make format-sdk`, part of `make test`, `make lint` and
   `make format`. Publishing is manual and only after those pass
   (`uv build`; `pnpm publish`, whose `prepublishOnly` runs type check,
   format check, tests and build).

## Consequences

- Developers get typed access without reading the OpenAPI document; API
  changes reach the TypeScript types through `make api-client`, and the
  Python contract test points at models that need updating.
- Two more packages to version. A breaking API change needs a major SDK
  version; the API itself versions by path (`/api/v1`).
- The MCP server ([ADR-0035](0035-mcp-server.md)) keeps its own small async
  client; it could move onto the Python SDK later if the SDK gains async.
- No async Python client yet: the sync client fits scripts, notebooks and the
  CLI. Endpoints beyond the requested set (news, the event stream, analysis)
  are reachable through the API directly and can be added in minor versions.

## Alternatives considered

- **Fully generated clients** (openapi-generator and similar): complete but
  verbose, with generated method names and a runtime library to maintain; the
  requested surface is small enough to write clearly by hand on top of
  generated types.
- **`openapi-fetch` in the TypeScript SDK** (as in the web app): one more
  runtime dependency for little gain over `fetch` here.
- **Click or Typer for the CLI:** nicer help output, but argparse covers seven
  commands without a dependency.
