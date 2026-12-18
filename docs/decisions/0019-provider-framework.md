# ADR-0019: External data provider framework

- **Status:** Accepted
- **Date:** 2026-12-18
- **Deciders:** WorldNexus maintainers (requested by the project owner)

## Context

ARCHITECTURE.md §5.1 sketched a `Connector` protocol for external sources,
due with the first connector in Phase 2. The project owner asked for it now,
as a reusable framework: a common `BaseProvider` interface with async HTTP,
authentication, timeouts, retries with exponential backoff, rate-limit
handling, response validation, provider-specific normalization, logging,
error reporting and health status; a registry that lets integrations be
added without changing the ingestion engine; configuration through
environment variables; a status endpoint with metadata, attribution, terms
and documentation links; mocked provider tests; no assumption that providers
are free and unlimited; and a contributor guide. The owner asked not to be
consulted on details, so the choices below were made and recorded here.

## Decision

1. **`BaseProvider[OutT]` replaces the sketched `Connector` protocol.** It
   lives in the `sources` module (which owns the source registry, host
   allowlists and source health, ARCHITECTURE.md §5.4, roadmap Phase 2) under
   `modules/sources/providers/`, and is exported from
   `worldnexus.modules.sources`. A provider implements two methods:
   `fetch(window) -> list[RawRecord]` (raw items, payload verbatim) and
   `normalize(record) -> OutT` (for event sources, `CanonicalEvent`).
   The framework's `collect(window)` does the rest: enablement and
   credential checks, health recording, logging, and per-record rejection
   (quarantine shape: `field`, `code`, `message`). Persisting raw records and
   normalized items stays with the ingestion engine (Phase 2), which only ever
   talks to `collect`.
2. **Provider code lives with the module it feeds**, in
   `modules/<module>/connectors/<source>.py` (ARCHITECTURE.md §4.2), and is
   **discovered through the `worldnexus.providers` entry-point group** declared
   in `apps/api/pyproject.toml`. Adding a provider adds files and one
   entry-point line; it never edits the framework, the registry or the
   ingestion engine, and the `sources` module never imports another module.
   The entry-point name must equal the provider's slug.
3. **Metadata is declared in code and validated at registration:** name,
   publisher, domain, homepage, documentation and terms URLs, attribution
   (text, URL, license), access policy, auth scheme, allowed hosts and the
   path of the repository's own review (`docs/data-sources/<slug>.md`).
4. **No provider is assumed free or unlimited.** Every provider declares an
   access model (`open`, `free_with_key`, `freemium`, `paid`) and at least one
   request budget (`N requests per period`; several windows, e.g. per minute
   and per day). The client enforces the budget before every attempt, retries
   included, so retries can never exceed a quota. Operators on a paid plan may
   raise the budget with `PROVIDER_<SLUG>_RATE_LIMITS`.
5. **Budgets and health are shared through Redis** (fixed-window counters,
   a cooldown key set from `429 Retry-After`, one health hash per provider),
   so API and worker processes see one budget. Redis remains disposable
   (losing it resets budgets and health, never domain data). In-memory
   backends exist for tests and single-process tools.
6. **HTTP client: `httpx2`**, moved from a dev dependency (it was already in
   the lockfile as the test client) to a runtime dependency. It is async,
   supports streaming (needed for the response size cap) and has a mock
   transport for tests. Rules: HTTPS only to allowlisted hosts, redirects
   followed by hand and allowlist-checked at every hop, a timeout covering the
   whole attempt including the body, a response size cap, retries on
   timeouts, connection errors, 408/425/429/5xx with exponential backoff and
   full jitter (`uniform(0, min(max, base·2^attempt))`), `Retry-After`
   honoured, and giving up instead of waiting longer than
   `PROVIDERS_RATE_LIMIT_MAX_WAIT_SECONDS`. 401/403 and other 4xx are not
   retried.
7. **Configuration:** framework defaults are `Settings` fields
   (`PROVIDERS_DEFAULT_*`, `PROVIDERS_*`); each provider reads
   `PROVIDER_<SLUG>_ENABLED` (default **false**), `_API_KEY`,
   `_TIMEOUT_SECONDS`, `_MAX_RETRIES`, `_RATE_LIMITS`, plus any fields of its
   own `ProviderSettings` subclass. Invalid values fail loudly. The compose
   `api` service now reads `.env` (`env_file`) so these variables reach it.
8. **Credentials never leave the process:** they are `SecretStr`, never
   logged (the client logs `scheme://host/path` only, and `httpx2`/`httpcore2`
   loggers are capped at WARNING because they log full URLs), and the status
   endpoint reports only whether one is configured.
9. **Health is passive**, derived from real fetches: `disabled`,
   `not_configured`, `unknown`, `healthy`, `degraded`, `down` (3 consecutive
   failures), `rate_limited`. A provider's own 429 is `rate_limited`, not a
   failure; running out of our own budget is not recorded at all. The status
   endpoint never calls a provider, so looking at it costs no quota.
10. **Status API:** `GET /api/v1/providers` and `GET /api/v1/providers/{slug}`
    return metadata, attribution, terms and documentation links, access model,
    the budget in force, auth state, configuration errors (variable names only)
    and health. 404 `provider_not_found`; 503 `provider_health_unavailable`
    when Redis cannot be read.
11. **No real provider ships with the framework.** Each needs its data-source
    review first (CLAUDE.md §2.7), so the registry is empty and the status
    endpoint returns an empty list until one merges. Tests use mock
    providers on `example.org`, labelled as fixtures (ADR-0010).

## Consequences

- One code path enforces timeouts, allowlists, budgets, retries and logging;
  a connector is mostly a response model and a mapping function.
- A misbehaving or rate-limited provider degrades only itself; its state is
  visible to operators without reading logs.
- Entry points are read when the package is installed: after adding one, run
  `uv sync` (the dev image does this on build).
- Fixed windows can allow up to twice a window's budget across a window
  boundary. Budgets should be set from the provider's documented limits, with
  headroom; a sliding window can replace this without changing providers.
- Celery scheduling, raw record storage and upserts remain Phase 2 work.

## Alternatives considered

- **A hand-maintained list of providers in the registry:** simpler, but every
  integration would edit core code, which the owner asked to avoid.
- **Scanning a package for provider modules:** no install step, but it forces
  all providers into one package instead of the module they feed.
- **`tenacity` / `aiolimiter` / a token-bucket library:** each covers one
  concern; budgets must be shared across processes in Redis anyway, and the
  retry rules are a few lines. No new dependency.
- **`aiohttp`:** capable, but `httpx2` is already locked, typed, and its mock
  transport keeps tests offline.
- **Active health probes:** would spend quota on providers that are not free.
