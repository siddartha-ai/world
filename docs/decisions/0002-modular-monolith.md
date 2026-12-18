# ADR-0002: Use a modular monolith

- **Status:** Accepted
- **Date:** 2026-12-17
- **Deciders:** WorldNexus maintainers

## Context

WorldNexus spans many domains (events, news, geo, weather, markets, cyber, AI
analysis). Each could plausibly be a service. The team is small, the product
is early, and the domains share a spatial-temporal spine (events and places)
that many features join against.

## Decision

Build the backend as a **single deployable Python package** (`worldnexus`)
divided into modules, one per bounded context, under
`apps/api/src/worldnexus/modules/`. The same image runs as the API, Celery
workers and Celery beat.

Boundary rules (summarized; full list in the architecture document §4.2):

1. Modules import each other only through the other module's package
   `__init__.py` (its public interface).
2. A module owns its tables (`<module>_<entity>` naming). No other module reads
   or writes them directly. Foreign keys across modules are allowed only into
   the shared spine modules `events` and `geo` (and `sources`, added by
   [ADR-0017](0017-initial-domain-schema.md)).
3. No cyclic module dependencies.
4. These rules will be enforced in CI by an import-contract check as soon as a
   second module exists.

Modules are created when their roadmap phase starts, not ahead of time.

## Consequences

- One build, one deploy, one database transaction boundary: simple local
  development and debugging.
- Refactoring across modules is an IDE operation, not an API migration.
- Clear boundaries keep the option to extract a module into a service later if
  a measured need appears (independent scaling, separate team).
- Risk: boundaries erode under deadline pressure. Mitigated by the automated
  import contract and code review against CLAUDE.md.
- All modules share one Python dependency set; a heavy dependency for one
  module (e.g. ML libraries for `analysis`) affects the image for all. We will
  revisit this with a separate worker image if it becomes a problem.

## Alternatives considered

- **Microservices:** independent deploys and scaling, but high operational
  cost (service discovery, distributed transactions, network failures,
  contract versioning) with no current need.
- **Unstructured monolith:** fastest at first, but becomes hard to change as
  domains grow; no path to extraction.
- **Serverless functions per source:** good for ingestion fan-out, poor fit for
  the spatial query API and local development.
