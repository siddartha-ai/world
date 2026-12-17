# ADR-0014: AI analysis behind a provider-neutral interface

- **Status:** Proposed (to be finalized at Phase 7 start)
- **Date:** 2026-12-17
- **Deciders:** WorldNexus maintainers

## Context

AI-powered event analysis (summaries, clustering, correlation, Q&A) is a core
goal, but model providers, prices and capabilities change quickly, and AI
output can be wrong. The decision on providers is not needed until Phase 7,
but the boundary rules affect the data model now.

## Decision

- All model access goes through an `analysis` module interface
  (`AnalysisProvider` protocol); no other module calls a model SDK directly.
- AI output is stored in `analysis_*` tables, never written into source-data
  fields, and always records: model identifier, prompt template version,
  input record IDs, and creation time.
- Every AI statement shown to a user is labelled as AI-generated and links to
  the source records it was derived from. Outputs without citations are not shown.
- AI jobs run on the `analysis` Celery queue with cost and rate limits from settings.
- Provider choice (hosted and/or local) is deferred to Phase 7.

## Consequences

- Providers can be swapped or mixed without touching domain modules.
- Clear separation lets users distinguish facts from interpretation.

## Alternatives considered

- **Call a provider SDK wherever needed:** fastest, but couples the codebase to
  one vendor and makes labelling inconsistent.
