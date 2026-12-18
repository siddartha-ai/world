# ADR-0016: API foundation: responses, errors, request IDs, logging, DI

- **Status:** Accepted
- **Date:** 2026-12-18
- **Deciders:** WorldNexus maintainers

## Context

Phase 1 needs the cross-cutting HTTP layer that every module will reuse:
a success body shape, error rendering, request correlation, logging, CORS and
a way for routes to get the database and Redis. [ADR-0008](0008-api-design.md)
fixed REST under `/api/v1` and Problem Details for errors, but left the
success shape open and put health endpoints outside the versioned prefix. The
project owner asked for `GET /api/v1/health` and `GET /api/v1/health/ready`.

## Decision

1. **Success envelope.** Every successful body is
   `{"data": <payload>, "meta": {"request_id": "..."}}`
   (`worldnexus.api.responses.ApiResponse[T]`). List endpoints will add their
   cursor to `meta` when they arrive (Phase 2).
2. **Errors.** RFC 9457 Problem Details (`application/problem+json`) with the
   extension members `code` (stable, machine-readable) and `request_id`, plus
   `errors` (location, message, type) for 422. Services raise
   `worldnexus.core.errors.AppError` subclasses, never HTTP exceptions.
   Unhandled exceptions become a 500 problem that reveals nothing internal;
   the traceback is logged.
3. **Request IDs.** A pure-ASGI middleware accepts an incoming `X-Request-ID`
   that matches `[A-Za-z0-9._-]{1,128}`, otherwise generates a UUID4 hex. It is
   returned in the `X-Request-ID` header, in `meta.request_id` and problem
   bodies, and on every log line (via a context variable).
4. **Logging.** Standard-library `logging` with a JSON formatter, one object
   per line on stdout; uvicorn's logs are routed through it and its access log
   replaced by one record per request (method, path without query string,
   status, duration). Level from `LOG_LEVEL`.
5. **CORS.** Off unless `CORS_ALLOW_ORIGINS` (comma-separated
   `scheme://host[:port]`) is set. Wildcards are rejected. GET only, no
   credentials, `X-Request-ID` exposed.
6. **Dependency injection.** The lifespan creates one `AppResources`
   (settings, async engine, async session factory, Redis client). Routes take
   `SettingsDep`, `DbSessionDep`, `DbEngineDep` or `RedisDep` (`Annotated`
   aliases in `worldnexus.api.dependencies`); tests override them with
   `app.dependency_overrides`.
7. **Health under the version prefix.** `GET /api/v1/health` (liveness, no
   backing services touched) and `GET /api/v1/health/ready` (real `SELECT 1`
   on PostgreSQL and `PING` on Redis, each with a 3 s timeout; 503 with
   per-check status when either fails). This amends ADR-0008, which had
   `/health/live` and `/health/ready` outside the prefix.
8. **OpenAPI** is served at `/api/v1/openapi.json`, with Swagger UI at
   `/api/v1/docs` and ReDoc at `/api/v1/redoc`; `make openapi` prints it.

## Consequences

- Every endpoint has the same shape, so the generated TypeScript client and
  the UI can unwrap `data` and show `request_id` on errors.
- No new dependencies: logging, request IDs and DI use the standard library,
  Starlette and FastAPI.
- Health probes now change with the API version. If a `/api/v2` ever ships,
  probes must be pointed at the new path or kept on v1.
- Logs are JSON even in development; read them with `make logs | jq` if needed.

## Alternatives considered

- **Bare payloads (no envelope):** simpler, but leaves no stable place for
  request IDs and pagination metadata.
- **structlog / python-json-logger:** nicer APIs, but a new dependency for
  what fewer than 60 lines of standard library do today.
- **`BaseHTTPMiddleware` for request IDs:** known issues with context
  variables and streaming; a pure ASGI middleware avoids them.
- **Health outside `/api/v1` (ADR-0008 as written):** conventional for
  orchestrator probes, but the project owner asked for versioned paths.
