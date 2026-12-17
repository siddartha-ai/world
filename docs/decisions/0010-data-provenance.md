# ADR-0010: Data provenance and the no-fabricated-data rule

- **Status:** Accepted
- **Date:** 2026-12-17
- **Deciders:** WorldNexus maintainers

## Context

An intelligence platform is only useful if people can trust it. Mixing
invented, simulated or unattributed data with real data, even temporarily,
destroys that trust and can mislead users about real-world events.

## Decision

1. Every stored record carries `source_id`, `source_url` (where the source
   provides one), `external_id` and `fetched_at`.
2. The platform **never invents, simulates or interpolates live data** in
   production code paths. If a source is down, the UI shows stale data with
   its age, or nothing, never a placeholder that looks real.
3. Fixture and demo data is labelled `fixture`, lives under test/fixture
   paths, and is loaded only by tests or an explicit, visibly-labelled demo mode.
4. AI-generated content is stored separately, labelled as AI-generated in API
   and UI, records the model and prompt version, and cites its source records.
5. Before a connector is merged, the source's license, terms of use,
   attribution requirements and rate limits are documented in
   `docs/data-sources/<source>.md` and in the source registry.
6. Raw payloads are retained per source retention policy for audit and replay.

## Consequences

- Every UI element can show "where did this come from?"
- Slightly more schema and code per source.
- Some attractive sources will be excluded because their terms forbid
  storage or redistribution.

## Alternatives considered

- **Attribution only in the UI layer:** loses provenance in exports and APIs.
- **Allow mock data in development builds:** too easy to leak into demos and
  screenshots that are mistaken for real information.
