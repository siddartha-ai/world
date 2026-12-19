# ADR-0028: Event correlation and knowledge graph

- **Status:** Accepted
- **Date:** 2026-12-19
- **Deciders:** WorldNexus maintainers (requested by the project owner)

## Context

The project owner asked for an engine that finds meaningful relationships
between events across intelligence categories, for example:

- natural disaster → infrastructure disruption;
- energy supply disruption → commodity price exposure;
- cyber vulnerability → affected software ecosystem;
- trade restriction → industry exposure.

It should use canonical events, extracted entities, time and geographic
proximity, category compatibility and evidence-based rules; store each
relationship's type, supporting evidence and confidence; support expiry or
re-evaluation; explain every relationship; and offer a knowledge graph view.
Relationships are labelled *directly documented*, *strongly supported
association*, *potential association* or *hypothesis*. "Avoid asserting
causation based only on temporal coincidence." "Use PostgreSQL relational
relationships initially. Do not add Neo4j unless benchmarks and query
requirements justify it." Evaluation fixtures and false-positive tests are
required.

The relationship stage (ADR-0024) already links events that are the same
incident, name the same actor or are close in place and time. Those links are
within-kind and say nothing about exposure. A full impact graph of entities,
countries and industries is a later roadmap item, not this one.

## Decision

1. **Deterministic rules, in one pure module** (`analysis/correlation.py`,
   version `r1`). Each rule names a driver side and an exposed side by
   category and subcategory, a time window (the exposed event may precede the
   driver only by a small reporting lag, and must follow it within the window,
   measured from the driver's end for long hazards) and the geography it
   needs. Four rules, one per relation type:
   - `infrastructure_disruption`: natural disaster or weather → infrastructure,
     power and fuel, airports and airspace, ports and shipping routes, service
     outages; within 150 km (400 km for wide hazards such as cyclones and
     floods), −6 h to +7 days.
   - `commodity_exposure`: energy facility, fuel supply, shipping route, port
     or piracy disruption → market movement or economic indicator, −6 h to
     +7 days, **only** when both reports name the same commodity (crude oil,
     natural gas, refined fuels, coal, uranium, electricity, container
     shipping).
   - `software_ecosystem_exposure`: vulnerability, malware or ransomware →
     service outage, data breach, ransomware or malware, −1 to +30 days, only
     with the same CVE identifier, the same company or organization, or (as a
     hypothesis) the same industry.
   - `industry_exposure`: sanctions or technology regulation → finance,
     energy, maritime, aviation and some technology events, −1 to +30 days,
     needing a shared company, or a shared country *with* a shared industry.
2. **Labels come from the signals, never from timing alone.**
   - *Directly documented*: a report on the exposed event attributes it to
     the driver with a causal phrase ("due to the earthquake", "knocked out
     by", "citing the sanctions"), or both cyber reports name the same CVE.
     The sentence is quoted as evidence. The rule's time and place conditions
     still apply, so a report blaming another earthquake far away is not
     taken for this one.
   - *Strongly supported association*: time, place and category fit and an
     independent detail corroborates it (a shared company, location,
     commodity or country, or the exposed report names the hazard).
   - *Potential association*: time, place and category fit, nothing more.
   - *Hypothesis*: a weak signal (country-level overlap when one event has
     no precise point; a shared industry only).
   - A report that **denies** the link ("not caused by the earthquake",
     "unrelated to") removes the correlation. Two precise points beyond the
     radius are not near, whatever country they share. A shared country alone
     is never a relationship (as in ADR-0021). Reports of one incident belong
     to deduplication, not correlation. Retracted events correlate with
     nothing.
3. **Confidence and expiry follow the label.** Each label has a confidence
   band (documented 0.85–0.95, strong 0.65–0.80, potential 0.45–0.60,
   hypothesis 0.20–0.35), adjusted within it by lag, distance and the number
   of shared details. Each label has a lifetime before re-evaluation
   (30, 14, 7 and 3 days).
4. **Explanations are generated from the signals** and only use causal words
   when a source documents the link, and then as the source's statement.
   Every other explanation ends by saying it is an association, not a cause,
   or a hypothesis to check.
5. **Storage in PostgreSQL** (migration `0010`): `analysis_event_correlation`
   holds the ordered pair (driver → exposed), relation type, label,
   confidence, explanation, evidence (JSONB: lag, distance, proximity basis,
   shared countries, entities, locations, industries and terms, hazard words,
   the quoted sentence and its record), supporting source record ids, rule
   version, `evaluated_at`, `expires_at`, `is_active` and `inactive_reason`,
   unique per pair and relation type. Plain relational rows with indexes on
   both ends answer the one- and two-hop reads this view needs; no graph
   database is added. Revisit only with benchmarks and queries that need it.
6. **An eleventh pipeline stage, `correlation` (r1),** runs after
   verification. For each event a record feeds it finds candidates through
   the events module's digests (new: `events_in_categories`, plus
   `nearby_events` and `events_sharing_actors`), loads their current text and
   extracted entities, evaluates every rule in both directions, keeps the
   strongest 25 per event and upserts them. Stored correlations of the event
   that no longer qualify are switched off with the reason, never deleted.
   `python -m worldnexus.analyze correlations` (`make analyze
   ARGS=correlations`) re-evaluates correlations past `expires_at`: each is
   refreshed, relabelled or switched off.
7. **Read API and view.** `GET /api/v1/analysis/events/{event_id}/correlations`
   (`depth` 1–2, `include_stale`) returns nodes (events) and edges
   (correlations with label, confidence, explanation and typed evidence), at
   most 40 nodes, expired and switched-off correlations only on request. The
   web app's `features/correlations` draws a radial SVG graph (no new
   dependency; each label has its own line pattern as well as colour; nodes
   are keyboard-reachable buttons) and a list view with the same data. It
   opens from analyst sources as "Related events".
8. **Evaluation.** `tests/fixtures/correlation_eval/cases.json` holds 25
   SYNTHETIC pairs: 13 that must correlate with a given type and label, 12
   traps that must not (timing alone, distant points in one country, an
   exposed event before the driver, outside the window, no shared commodity,
   a denied link, one incident, no rule for the categories, a shared country
   only, different vendors, a documented link to an earthquake elsewhere, a
   retracted report). The unit tests require zero false positives and every
   expected label.

## Consequences

- Correlations are reproducible and explainable: the same events and rule
  version give the same label, and every label lists its reasons.
- Recall is limited by the rules and their vocabularies, by the extracted
  entities, and by bounded candidate queries (50 per query, newest first),
  so on a busy day older candidates can be missed. A pair is also only
  evaluated when one of its events is processed or re-evaluated.
- Causal phrase detection is English-only and pattern-based; an attribution
  phrased another way is labelled by the other signals instead.
- No model is used. A model could later propose correlations, but they would
  have to be checked against these signals, as extraction is (ADR-0025).
- A graph library and entity, country and industry nodes are left to the
  later impact-graph work, which can read this table.

## Alternatives considered

- **Neo4j or another graph store:** a second data store and process for
  one- and two-hop reads PostgreSQL already serves. Rejected for now, as the
  brief asks.
- **Reusing `analysis_event_link`:** its links are never causal by design and
  have no label, expiry or active flag; mixing the two would blur both.
- **Scoring by co-occurrence counts or embeddings:** produces associations
  from timing and wording alone, which the brief rules out.
