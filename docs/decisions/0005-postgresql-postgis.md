# ADR-0005: PostgreSQL with PostGIS as the system of record

- **Status:** Accepted
- **Date:** 2026-12-17
- **Deciders:** WorldNexus maintainers

## Context

Almost every WorldNexus record has a location and a time. We need spatial
indexing (bounding box, radius, intersection), relational integrity for
provenance, JSON for source-specific attributes, and mature tooling.

## Decision

- **PostgreSQL 18 with PostGIS 3.7** is the single system of record.
  (Amended by [ADR-0015](0015-local-dev-environment.md): locally we use the
  multi-arch `imresamu/postgis:18-3.6-trixie` image, PostGIS 3.6, because
  `postgis/postgis` has no arm64 build.)
- Geometries are stored as `geometry(..., 4326)` (WGS 84). Distance-sensitive
  queries cast to `geography` where accuracy over large areas matters.
  (Amended by [ADR-0017](0017-initial-domain-schema.md): event locations are
  stored as `geography(Point, 4326)`, with a second GiST index on
  `location::geometry` for bounding boxes.)
- Spatial columns get GiST indexes; time columns get B-tree (or BRIN for large
  append-only tables).
- Source-specific fields go in validated `JSONB` `attributes`; anything queried
  often is promoted to a real column.
- Table names are prefixed by owning module (`events_event`, `sources_source`).

PostgreSQL 19 images exist but the PostGIS image maintainers still recommend
18 for production; we revisit at a later phase.

## Consequences

- One database to back up, secure and reason about.
- Spatial queries and clustering run where the data is.
- Time-series-heavy domains (weather, markets) may need partitioning; to be
  measured in Phases 4–5 before adding anything.

## Alternatives considered

- **MongoDB with geo indexes:** flexible schema but weaker relational
  integrity and spatial functionality.
- **Separate time-series DB / search engine now:** premature; adds operational
  burden before any measured need.
