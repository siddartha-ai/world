# ADR-0024: Intelligence processing pipeline

- **Status:** Accepted
- **Date:** 2026-12-18
- **Deciders:** WorldNexus maintainers (requested by the project owner)

## Context

The project owner asked for an intelligence processing engine: source records
go through content extraction, normalization, event classification, entity
extraction, deduplication, relationship identification, evidence storage and
intelligence summaries. Each stage must be its own service and testable on its
own; processing status and failures must be stored; failed work must be
retryable; the same record must not be processed twice; model and rule
versions must be tracked; source provenance kept; original source records
never overwritten; results deterministic where possible; model (LLM) use
optional and provider-independent; and operators need an admin API showing
pipeline health and failed jobs. The owner asked not to be consulted on
details, so the choices below were made and recorded here.

This pulls part of Phase 7 forward. [ADR-0014](0014-ai-analysis-boundary.md)
(Proposed) set the boundary rules for AI analysis; this ADR implements them for
the processing pipeline and amends two points (see Consequences). The
deterministic enrichment and deduplication of
[ADR-0021](0021-enrichment-and-deduplication.md) stays where it is: the
pipeline reads its results instead of repeating them.

## Decision

1. **One job per record version.** A job is keyed by
   `(source_record_id, content_hash, pipeline_version)` (unique), in
   `analysis_processing_job`. Re-enqueueing the same content is a no-op, so a
   record is never processed twice by the same pipeline version. A changed
   record (new hash) or a new pipeline version gets a new job. Records are
   found through a cursor over `sources_source_record (updated_at, id)`
   (`analysis_pipeline_cursor`) that re-reads a 10-minute overlap, so a record
   committed late is not skipped; the unique key absorbs the re-reads.
2. **Eight stages, each a small service with a version.** `extraction` (x1),
   `normalization` (n1), `classification` (k1 + rules c1), `entities` (t1 +
   rules r1), `deduplication` (d1), `relationships` (l1), `evidence` (v1),
   `summaries` (s1). Each implements one `Stage` protocol (`run(context) ->
   StageOutput`) in `modules/analysis/stages/`, and its output is a frozen
   Pydantic model. `PIPELINE_VERSION` is built from the stage versions, so a
   rule change produces new jobs instead of silently mixing results.
3. **Stage runs are stored and reused.** Each stage runs in its own
   transaction and writes an `analysis_stage_run` row (status, version,
   output JSON, error, timings). On retry, stages that already succeeded at the
   same version are reused, so a failure in `summaries` does not repeat
   extraction. Failures record the error class and a bounded message (never
   source text or credentials).
4. **Retry with backoff, then dead.** Jobs are claimed with
   `FOR UPDATE SKIP LOCKED`, so workers never share a job; a `running` job
   whose lock is older than 30 minutes is re-claimed. A failed job waits
   1 min × 2^(attempt−1) (capped at 6 h) and becomes `dead` after
   `ANALYSIS_PIPELINE_MAX_ATTEMPTS`. A job whose record changed or was
   quarantined becomes `superseded`. Operators retry failed or dead jobs
   through the admin API or `make analyze ARGS="retry --dead"`.
5. **Originals are never overwritten.** Raw payloads stay in
   `sources_source_record`. The pipeline writes derived rows only:
   `analysis_record_content` (the extracted original fields plus the
   normalized text and its hash), `analysis_classification`,
   `analysis_extracted_entity` (with character offsets into the stored
   text), `analysis_evidence_passage` (with a PostgreSQL full-text vector),
   `analysis_event_link`, and the existing summary/claim/evidence tables
   (ADR-0017). Each row carries the job, how it was produced (method `source`
   or `rule`; summaries and claims: producer `rule`, `ai` or `human`) and the
   rule, model and prompt versions. A newer
   version marks older content and passages not current; nothing is deleted.
6. **Deterministic by default.** Classification uses the source's own category
   first, then keyword rules over the taxonomy; ties give no category, and a
   single matching cue is flagged uncertain. Entity rules return mentions only
   when they appear in the text (or were supplied by the source), with
   relative dates and bare place names marked uncertain. Relationships are
   `same_incident` / `possibly_same_incident` (from ADR-0021 grouping),
   `shared_actor` (within 72 h) and `co_located` (within 50 km and 48 h); a
   shared country alone never links events and no link claims causation.
   Summaries come from a fixed template (`s1`) whose sentences are claims
   linked to their source records.
7. **Language models are optional, provider-independent and off by default.**
   `ANALYSIS_LLM_PROVIDER=none|anthropic|openai-compatible`. Both providers
   are called over plain HTTPS with the existing `httpx2` dependency, so no
   vendor SDK is added; the `openai-compatible` provider covers hosted and
   local servers. Model output is parsed as JSON and validated with Pydantic;
   every model statement must cite passages it was given, and an invalid
   citation, refusal, truncation, timeout or error falls back to the template
   with the reason recorded. Source text reaches a model only inside
   `<passage>` elements with markup neutralized, with instruction-like
   passages flagged, and rules that tell the model to treat passages as data.
   The API key stays in backend settings.
8. **Runs on its own queue.** A Celery beat entry (`analysis:pipeline`,
   every `ANALYSIS_PIPELINE_INTERVAL_SECONDS`) puts `analysis.run_pipeline`
   on the `analysis` queue, served by a separate `analysis-worker` compose
   service, so slow analysis never delays ingestion.
9. **Admin API behind a token.** `GET /api/v1/admin/pipeline` (health:
   jobs by status, oldest due job, per-stage successes, failures and mean
   duration over 24 h, feed position, and the LLM provider without its key),
   `GET /admin/pipeline/jobs` (filtered, keyset-paginated),
   `GET /admin/pipeline/jobs/{id}` (stage runs and errors),
   `POST /admin/pipeline/jobs/{id}/retry` and
   `POST /admin/pipeline/jobs/retry-dead`. They need
   `Authorization: Bearer <ADMIN_API_TOKEN>` (at least 32 characters,
   compared in constant time); with no token configured they answer 404.
   This is a stop-gap until the `identity` module provides real accounts.

## Consequences

- Amends [ADR-0014](0014-ai-analysis-boundary.md): the provider interface is
  `LLMProvider` in `modules/analysis/llm.py` (not `AnalysisProvider`), and
  rule-produced analysis (`producer = rule`) is stored in the same tables as
  model output, attributed to `worldnexus-rules` with a template version.
  ADR-0014's other rules (no model calls outside `analysis`, citations
  required, own queue) are implemented here. Provider choice stays open: none
  is required to run the pipeline.
- New process: `analysis-worker`. New tables: 8 (`analysis_*`), migration 0006.
  New settings: `ANALYSIS_*` and `ADMIN_API_TOKEN` (`.env.example`).
- Storage grows with every record version (derived text, passages, entities).
  Old versions are kept for provenance; a retention policy is Phase 8 work.
- Rule quality is a first estimate. AI-assisted classification and entity
  extraction, with a measured evaluation set, are the next step.
- The admin token is a single shared secret; there are no per-user roles yet.

## Alternatives considered

- **Extend the ADR-0021 enrichment step inside ingestion.** Simple, but ties
  slow analysis to ingestion transactions and has no per-stage retry.
- **A workflow engine (Temporal, Prefect, Celery canvas chains).** Adds a
  dependency or process for what one table of jobs and one of stage runs does.
- **Vendor SDKs for model providers.** Convenient, but adds a dependency per
  vendor; two small HTTP adapters cover the needed surface.
- **Process events instead of source records.** Events are derived and may
  merge reports; records are the unit of provenance and change detection.
