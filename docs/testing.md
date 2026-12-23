# Testing

How WorldNexus is tested, what each suite covers and how to run it. The
decision behind it is [ADR-0009](decisions/0009-testing-strategy.md). The rules
in [CLAUDE.md](../CLAUDE.md) apply: tests never call live third-party services,
fixtures come from recorded real responses or are labelled `SYNTHETIC`/`fixture`,
and nobody reports a suite as passing without running it.

## Suites

| Suite | Tools | Where | Run with |
|---|---|---|---|
| Backend unit | Pytest, HTTPX (`httpx2`) in process | `apps/api/tests/unit` | `make test-api` |
| Backend integration | Pytest against real PostGIS and Redis | `apps/api/tests/integration` | `make test-api` |
| Connector contract | Pytest, recorded responses replayed by a mock transport | `apps/api/tests/unit/connectors`, fixtures in `apps/api/tests/fixtures/<source>/` | `make test-api` |
| Frontend unit and component | Vitest, React Testing Library, jsdom | `apps/web/src/**/*.test.ts(x)`, `apps/web/tests` | `make test-web` |
| MCP server | Pytest, in process and over stdio | `apps/mcp/tests` | `make test-mcp` |
| SDKs and CLI | Pytest, Vitest | `sdks/python/tests`, `sdks/typescript/tests` | `make test-sdk` |
| Plugins | Pytest + `worldnexus.plugins.testing` | `plugins/<plugin>/tests` | `make test-plugins` |
| End to end | Playwright (Chromium) on the whole stack | `e2e/` | `make e2e` |
| Desktop app | Vitest (unit); Playwright driving Electron (journey 11); a smoke test for packaged builds | `apps/desktop/tests` | `make test-desktop`; journey: `pnpm test:e2e` in `apps/desktop` ([desktop](desktop/README.md)) |
| Live smoke (optional) | Pytest, one real request per provider | `apps/api/tests/live` | `make test-live` |
| Read API benchmark (optional) | Synthetic events in a separate database | `apps/api/tests/perf/benchmark.py` | `uv run python -m tests.perf.benchmark` ([performance.md](deployment/performance.md)) |

GitHub Actions ([ci.yml](../.github/workflows/ci.yml)) runs `make lint`,
`make test` and `make e2e` on every pull request and push to `main`; a failed
browser run keeps its report as an artifact. A second workflow
([audit.yml](../.github/workflows/audit.yml)) runs `make audit`, also weekly.

`make test` runs every suite except end to end and live. `make coverage` runs
the backend and frontend suites with coverage reports (below).

### What the backend suites cover

- **Database**: migrations up and down on a clean database, models against
  migrations, constraints, spatial queries, repositories
  (`tests/integration/db/test_migrations.py`, `test_constraints.py`,
  `test_spatial.py`, `test_repositories.py`).
- **Provider adapters**: each connector parses recorded or labelled fixture
  responses; the HTTP client's timeouts, retries, size limits, host allowlist
  and rate-limit budgets (`tests/unit/connectors`, `tests/unit/providers`).
- **Ingestion pipeline**: storing, linking, updates, retractions, quarantine,
  enrichment and deduplication, end to end on PostGIS and Redis with the
  recorded GDELT export (`tests/integration/db/test_ingestion_pipeline.py`,
  `test_enrichment_processing.py`).
- **AI citation validation**: model output must cite retrieved passages only and
  cover every statement; instructions inside sources stay data; unusable model
  answers fall back to quoted passages (`tests/unit/analysis/test_llm_and_grounding.py`,
  `test_analyst.py`, `tests/integration/db/test_analysis_pipeline.py`).
- **HTTP API**: every router against real PostGIS, the Problem Details error
  format, request IDs, rate limits, API keys, body limits and security headers
  (`tests/integration/db/test_*_api.py`, `tests/unit/test_*.py`,
  `tests/unit/test_security_regressions.py`).

### What the frontend suites cover

- **Components**: design-system primitives, severity, data table, dialogs,
  states (`src/components/**`).
- **State management**: URL state for global filters, the overview, replay and
  the impact graph; Scenario Lab drafts; TanStack Query hooks against a mocked
  API client (`*-state.test.ts`, `global-filters.test.ts`, page tests).
- **Globe interaction**: marker clustering and aggregation, the globe view's
  WebGL fallback, marker clicks and camera moves through a mocked globe
  (`src/features/globe/*.test.ts(x)`, `src/features/overview/*.test.ts(x)`).
  Real WebGL picking is covered end to end (below).
- **Security rules**: no `dangerouslySetInnerHTML`, `eval` or unchecked link
  targets (`tests/security.test.ts`); token contrast (`tests/design-tokens.test.ts`).

## Critical user journeys (end to end)

`e2e/tests/journeys.spec.ts` (and `mobile.spec.ts` for journey 10) runs these in headless Chromium against the web app,
the API, PostGIS and Redis, on a database seeded from recorded real data:

| # | Journey | Test |
|---|---|---|
| 1 | Open the global dashboard | `1. opens the global dashboard` |
| 2 | Load real event data | `2. loads real event data from the API` (API and list view) |
| 3 | Select a globe marker | `3 and 4. selects a globe marker ...`: finds a marker on the rendered WebGL globe, hovers until its tooltip shows and clicks, zooming through clusters |
| 4 | Open event details | same test: the details dialog with the event's title and source records |
| 5 | Filter events by country | `5. filters events by country` (country picker, `?country=UA`) |
| 6 | Search for an event | `6. searches for an event` (Live Intelligence search, `?q=Kyiv`, then the event's page) |
| 7 | Open source evidence | `7. opens source evidence for a cited record` (AI Intelligence: a cited source's link and its Evidence drawer) |
| 8 | Generate an intelligence summary | `8. generates a grounded intelligence summary` (cited passages, limitations) |
| 9 | Navigate to country intelligence | `9. navigates to country intelligence` (sidebar, period, profile) |
| 10 | Use the mobile companion on a phone | `10. uses the mobile companion on a phone` in `e2e/tests/mobile.spec.ts` (Pixel 7 emulation, touch): feed, event details and back, the SVG globe with no canvas and a cluster's events, search to a country profile, watch it, Saved and Alerts, device notifications through the `/m/` worker, the desktop view |
| 11 | Set up the desktop app | `11. sets up the desktop app and reads from the server` in `apps/desktop/tests/e2e/desktop.spec.ts` (Electron, run separately with `pnpm test:e2e`): first-run settings on `worldnexus://app`, no Node.js in the renderer, https rule for remote servers, connection check, an API key added by the main process (a key the server does not know gets a 401) and never present in the page, notification setting, overview and a country profile read through the shell, navigation away blocked, settings kept across a restart |
| 12 | Read the headlines of a domain page | `12. reads the headlines of a domain page` (Infrastructure, then Finance from the sidebar; the word each headline is listed for) |

**Test data.** `make e2e` drops and recreates a separate `<POSTGRES_DB>_e2e`
database (never the development one), migrates it and runs
`python -m tests.e2e_seed`: the recorded GDELT 2.0 export in
`apps/api/tests/fixtures/gdelt-events` (real rows captured 2026-12-18) goes
through the real connector, ingestion, enrichment and the intelligence pipeline,
rule-only. The headlines of the same quarter hour come from a recorded excerpt in
`apps/api/tests/fixtures/gdelt-articles`. A second api and web (`api-e2e`, `web-e2e`, compose profile `e2e`)
serve that database, and Playwright runs in Microsoft's Playwright image.

**Time.** The recording is from 2026-12-18, so the browser clock starts at the
capture time (`page.clock.install`, then time flows) and "the last 24 hours" means
the hours around it. Windows the server counts from its own clock use long
periods instead: questions say "this year" and country profiles use 1Y ("Last year" on the mobile companion). Those
two journeys need re-recording after December 2027 (`make record-fixtures` for
the GDELT fixture, then update `CAPTURED_AT` in `e2e/tests/support.ts` and
`apps/api/tests/e2e_seed.py`).

## Resilience

| Scenario | Expected behaviour | Tests |
|---|---|---|
| External provider unavailable | The run fails and records why; stored events are kept, nothing is retracted; other providers are unaffected; the next run starts from the last success | `test_ingestion_pipeline.py`: `test_an_unreachable_provider_fails_the_run_and_keeps_stored_events`, `test_a_failing_provider_fails_only_its_own_run`; `tests/unit/providers/test_http_client.py` (retries, timeouts) |
| Redis unavailable | Reads keep working from the database; rate limits fail open (logged); provider health says it cannot be read (503); readiness reports Redis down; a Redis failure inside a request is a 503 `cache_unavailable` | `tests/integration/db/test_resilience.py`, `tests/integration/test_health_ready.py` |
| Database unavailable | Data endpoints answer 503 `database_unavailable` with `Retry-After: 30` and no driver details; liveness still answers; readiness reports the database down | `test_resilience.py`, `test_health_ready.py` |
| Invalid provider response | An HTML error page, truncated JSON or a wrong shape fails the run without storing events or echoing the body; single invalid records are quarantined and the rest ingested | `test_ingestion_pipeline.py`: `test_an_invalid_provider_response_fails_the_run_and_stores_nothing`, `test_invalid_records_are_quarantined_and_the_rest_ingested`; connector contract tests |
| Duplicate ingestion | Re-running the same data changes nothing; concurrent runs of one provider are skipped; duplicate reports are grouped, both kept | `test_rerunning_the_same_data_changes_nothing`, `test_concurrent_ingestion_of_one_provider_is_skipped`, `test_enrichment_processing.py`, `tests/unit/events/test_dedup.py` |
| Missing location | Events without a place are listed and filtered like any other but left out of the globe's points; place names that cannot be resolved stay unlocated rather than guessed | `test_events_api.py` (the `unplaced` fixture event), `tests/unit/events/test_enrichment.py` (location checks) |
| LLM timeout | A timed-out model call is reported as unavailable and not retried inside the request; the analyst answers with quoted passages and says the model could not be used | `test_llm_and_grounding.py::test_a_timeout_is_unavailable_and_not_retried`, `test_analysis_pipeline.py::test_analyst_falls_back_to_quoted_passages_when_the_model_times_out` |
| Empty event feed | An empty provider response creates nothing and succeeds; on an empty database every read endpoint returns empty results, the timeline zero buckets and the analyst "no evidence" | `test_empty_response_creates_no_events`, `test_resilience.py::test_an_empty_database_gives_empty_results_not_errors`, `tests/unit/connectors/test_usgs_earthquakes.py::test_empty_feed_produces_nothing`; web: `overview-page.test.tsx` error and empty states |

## Coverage

`make coverage` writes:

- `apps/api/coverage/html/index.html` and `apps/api/coverage/coverage.xml`
  (coverage.py with branch coverage over `worldnexus`);
- `apps/web/coverage/index.html` and `apps/web/coverage/lcov.info` (V8, over `src`,
  without the generated API types).

Coverage is reported, not gated (ADR-0009). Measured 2026-12-19: backend 92%
(statements and branches combined), frontend 87.9% of lines and 72.8% of
branches.

## Not covered yet

- Browsers other than Chromium, and phone layouts, end to end.
- End-to-end runs with a language model configured (model mode is covered by
  backend tests with fixture model responses only).
- The production stack (`docker-compose.prod.yml`) has no automated test; it
  was verified by hand from a clean checkout (steps in
  [deployment/vps.md](deployment/vps.md)).
