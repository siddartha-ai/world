# ADR-0009: Testing strategy: Pytest, Vitest, Playwright

- **Status:** Accepted
- **Date:** 2026-12-17
- **Deciders:** WorldNexus maintainers

## Context

Correctness of ingestion and spatial queries is central to trust. Results must
be reproducible and never depend on live third-party services.

## Decision

- **Pytest** for backend unit and integration tests. Integration tests run
  against real PostGIS and Redis (Docker Compose services), not mocks.
- **Connector contract tests** parse recorded real responses stored under
  `tests/fixtures/<source>/`, each with a sidecar note of capture date and URL.
- **Vitest** (with Testing Library) for frontend units and components.
- **Playwright** for end-to-end journeys in `e2e/`.
- CI never calls live external sources.
- Nobody (human or AI) reports tests as passing without running them; pull
  requests state which suites were run.
- Coverage is reported, not gated, until Phase 2; then a floor is set for
  service and parser code.

### Update 2026-12-19: end-to-end data and resilience

- End-to-end journeys run on a separate `<POSTGRES_DB>_e2e` database seeded by
  running the recorded GDELT 2.0 export through the real connector, ingestion
  and analysis pipeline (`python -m tests.e2e_seed`), never on hand-written rows
  or the development database. The browser clock starts at the capture time.
- Compose profile `e2e` adds `api-e2e`, `web-e2e` and Microsoft's Playwright
  image (`mcr.microsoft.com/playwright`, pinned to the `@playwright/test`
  version). Dev and test tooling only: nothing ships in a runtime image.
- Coverage is measured with coverage.py (pytest-cov) and Vitest's V8 provider
  and reported by `make coverage`, still without a gate.
- A database or Redis outage during a request is a `503` Problem Details response
  with `Retry-After`, and has tests ([testing.md](../testing.md#resilience)).

## Consequences

- High confidence in spatial behavior and migrations.
- Integration tests need Docker locally and in CI.

## Alternatives considered

- **Mock the database:** fast, but cannot reproduce PostGIS semantics.
- **Testcontainers:** good isolation, extra dependency; Compose services are
  sufficient for now.
- **Cypress:** viable, but Playwright has better multi-browser support.
