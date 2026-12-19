# ADR-0027: Evidence and source verification engine

- **Status:** Accepted
- **Date:** 2026-12-19
- **Deciders:** WorldNexus maintainers (requested by the project owner)

## Context

The project owner asked for an evidence and source verification engine:

- a claims table with claim-to-source relationships and supporting and
  contradicting evidence;
- publication and retrieval timestamps, source type metadata, a source
  independence assessment, evidence quality indicators, claim confidence
  metadata and provenance history;
- detection of several articles that come from one press release or
  syndicated report ("do not equate the number of articles with the number of
  independent sources");
- an evidence panel in the frontend, with every AI conclusion traceable to
  supporting records;
- clear labels for primary source, secondary reporting, official statement,
  unverified report and AI inference ("do not label a source as verified
  merely because it is accessible");
- tests for evidence relationships and conflicting reports.

`analysis_claim` and `analysis_claim_evidence` already existed
([ADR-0017](0017-initial-domain-schema.md)), filled by the summaries stage
([ADR-0024](0024-intelligence-processing-pipeline.md)), and key statements
with modality are stored by the interpretation stage
([ADR-0025](0025-ai-assisted-extraction.md)).

## Decision

1. **Source type is provider metadata.** `ProviderMetadata.source_type`
   (`primary`, `official`, `news`, `aggregator`, default `unknown`) is
   reviewed with a source's terms, recorded in its `docs/data-sources/` file,
   and copied to `sources_source.source_type`. USGS and Open-Meteo are
   `primary`, GDELT is `aggregator`.
2. **A tenth pipeline stage, `verification` (y1),** runs after summaries. For
   each event the record feeds, it pools the current records of the event and
   the reports grouped with it, under a per-event advisory lock, and:
   - reads **source-reported claims** from key statements: counts of deaths,
     injured, missing and displaced people, and earthquake magnitudes, as
     exact values, bounds ("at least 12") or approximations, stored as claims
     with a key such as `deaths=12`;
   - attaches evidence from every pooled record that mentions the same
     measure: `supports` (same value), `context` (compatible, less specific,
     or speculative) or `refutes` (incompatible value);
   - labels and grades the evidence of the event's **summary claims** (rule
     template or model), which keep citing only the records they cited.
3. **Independent origins, not article counts.** Records are one origin when
   they share a publisher (host of the record URL, or the provider when there
   is none), have near-identical text (Jaccard ≥ 0.5 on word 5-shingles;
   identical text for short records), carry the same wire report (a `(Reuters)`
   style tag) or repeat the same press release or statement. For a claim,
   statements attributed to the same speaker are merged too. Each evidence row
   stores its origin key and a note saying why it was grouped.
4. **Labels say who speaks.** `primary_source` (the source's own
   measurement), `official_statement` (an official body, directly or quoted by
   name), `secondary_reporting` (news or aggregators), `unverified_report`
   (speculative wording, or a source whose type is unknown). A claim written by
   a model has basis `ai_inference`, whatever it cites; rule template sentences
   are `rule_derived`; values read from sources are `source_reported`. No label
   or status means "verified".
5. **Assessment.** Unverified reports are listed but never counted.
   `supported` needs two independent origins, or the primary source that
   measured the value, and no counted contradiction; any independent
   contradiction makes both sides `disputed`; anything else is `unverified`.
   `refuted` is left for a person. Later, higher counts are not read as
   corrections: the claim is disputed with a note that counts are often
   revised. Confidence (0–1) follows the same rules and comes with a written
   rationale.
6. **Quality indicators** per evidence row: `high`, `medium` or `low`, with
   flags (no publication date, retrieved over a week late, no link, unverified,
   anonymous attribution, copy of another report, source type unreviewed).
7. **Provenance history.** `analysis_claim_history` gets a row on a claim's
   first assessment, whenever its status, confidence or counts change, and when
   a source-reported claim stops being stated by any current record (it is
   then no longer current, but kept).
8. **Read API and panel.** `GET /api/v1/analysis/events/{event_id}/evidence`
   returns the event's current claims (disputed first) with evidence, origins
   and history. `features/evidence` renders it as text only (`EvidencePanel`,
   and `EvidenceDrawer`, opened from analyst answer sources that belong to an
   event).

Schema changes are migration `0009`.

## Consequences

- Claims are only as good as the rules that read them: the measures cover
  casualty counts and magnitudes. Other claim types (prices, dates, who did
  what) are not compared yet, and statements the rules cannot read produce no
  claim rather than a guessed one.
- Independence is approximate. Two outlets that rewrite the same press release
  in their own words, without saying so, can look independent; one outlet with
  two genuinely separate reporters looks like one origin. Notes on every row
  make the grouping auditable.
- Every new record of an incident recomputes the claims of the whole group, so
  cost grows with group size (bounded by the deduplication stage's 50 peers).
- Assessments change as records arrive; the history table keeps the trail.
- `source_type` defaults to `unknown`, so a new provider's records are
  unverified reports until someone reviews it.

## Alternatives considered

- **Count articles as sources.** Explicitly rejected by the owner, and it
  rewards syndication.
- **Let a model judge support and contradiction.** Non-deterministic and hard
  to audit; it may come later as an extra, labelled signal.
- **A separate claims service or graph database.** The relational tables
  already hold claims and evidence; a new store is not needed (and correlation
  is ADR-0028's question).
- **Mark the latest count as the truth.** Recency is not accuracy; showing the
  dispute with its dates is more honest.
