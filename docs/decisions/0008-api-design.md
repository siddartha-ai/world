# ADR-0008: REST API conventions

- **Status:** Accepted; health endpoint paths amended by [ADR-0016](0016-api-foundation-conventions.md)
- **Date:** 2026-12-17
- **Deciders:** WorldNexus maintainers

## Context

The frontend and potential third-party consumers need a stable, predictable
API with spatial and temporal querying.

## Decision

- REST + JSON under `/api/v1`. Breaking changes require `/api/v2`.
- The FastAPI-generated OpenAPI document is the contract; the TypeScript client
  is generated from it.
- Spatial payloads are GeoJSON (RFC 7946), coordinates `[lon, lat]` in WGS 84.
- Timestamps ISO 8601 UTC with `Z`.
- Cursor pagination for lists; common filters `bbox`, `start`, `end`,
  `category`.
- Errors as RFC 9457 Problem Details.
- ~~`/health/live` and `/health/ready` outside the versioned prefix.~~
  Amended by [ADR-0016](0016-api-foundation-conventions.md): health is
  `/api/v1/health` and `/api/v1/health/ready`.
- Every response that contains source data includes attribution fields.

## Consequences

- Predictable endpoints; easy to cache at the HTTP layer.
- GraphQL-style flexible querying is not available; we add purpose-built read
  endpoints for the UI instead.

## Alternatives considered

- **GraphQL:** flexible, but adds schema tooling and caching complexity.
- **gRPC:** poor fit for browsers without a proxy.
