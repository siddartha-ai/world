# ADR-0041: Transparent risk indicators

- **Status:** Accepted
- **Date:** 2026-12-22
- **Deciders:** WorldNexus maintainers (requested by the project owner)

## Context

Playbook Prompt 34 asked for evidence-based risk indicators built from
historical observations, event frequency, geographic exposure and dependency
data, with documented inputs, limitations, uncertainty and methodology,
evaluated against historical data, and without unsupported predictive claims
or indicators presented as certainties.

What exists: stored events with categories, severities, country placements and
sources; polling windows per source (`sources_ingestion_run`, used by replay,
ADR-0033); country profiles (ADR-0030). What does not exist: any dependency
data (trade, energy, supply chains), population or asset exposure layers, or
labelled outcomes that a predictive model could be trained or scored on.

## Decision

1. **Descriptive indicators, no forecast and no composite score.** A new
   module `modules/risk` computes, per country and category, three indicators
   that each keep their inputs:
   - **Activity against the usual range.** Events in the last 7 or 30 days
     compared with a 90% range from the previous eight windows of the same
     length. The range is a Poisson quantile range on the smoothed mean, or a
     negative binomial one when the baseline varies more than a Poisson count
     would (variance above mean). States: `above_usual`, `within_usual`,
     `below_usual`, `insufficient_history` (fewer than four covered baseline
     windows), `incomplete_coverage` (the current window was polled for less
     than 80% of the time).
   - **Severity mix.** The share of rated events that are severe or extreme,
     with a 90% Wilson interval, stated only from five rated events.
   - **Geographic concentration.** The country's share of the world's events
     in that category in the window.
   No indicator is combined with another into a score, a rank or a colour
   scale: weights would be arbitrary, and a single number reads as a
   probability. The overview lists only the country and category pairs above
   their usual range, sorted by observed over expected.
2. **Coverage decides what is compared.** A window counts only if every source
   that contributed events to that country and category was polled for at
   least 80% of it (from ingestion windows). Before a source's first stored
   event its windows count as not covered, so a newly connected source does
   not look like a surge; a source that records no polling windows makes
   coverage unknown, which is accepted but reported.
3. **Dependencies are reported as unavailable.** No connected source provides
   dependency data, so the API returns `dependencies.status = "unavailable"`
   with the reason rather than a proxy built from news mentions.
4. **The method is evaluated on a recorded catalogue.** The USGS FDSN event
   catalogue for M5.5+ earthquakes, 2016–2025 (4,582 events, public domain),
   was fetched once and stored unchanged (gzipped) as a fixture with a capture
   note. `make risk` replays the method over every region with at least 30
   events and reports how often the next window fell inside, above or below
   the 90% range, against a Poisson-only range. Results and their reading are
   in [risk-intelligence.md](../architecture/risk-intelligence.md); a
   regression test pins them.
5. **Read API and views.** `GET /api/v1/risk/countries/{code}` and
   `GET /api/v1/risk/overview` (`window_days` 7 or 30), public and rate
   limited like the other read routes, versioned by `method_version`
   (`risk-v1`). The country profile (desktop and mobile) shows a "Risk
   indicators" card and the countries page an "Unusual activity" card; each
   says "not a forecast", explains every number in a sentence and lists the
   limitations.

No migration, no new dependency, no new process: indicators are computed on
request from existing tables (two grouped queries per request, bounded to
nine windows).

## Consequences

- Indicators are only as good as source coverage. GDELT measures news
  attention, not incidents; the card and the docs say so.
- Earthquake data shows the range is somewhat conservative (more than 90% of
  next windows fall inside) and that the overdispersion check matters: with a
  Poisson-only range, 90-day windows fall above the range 7.1% of the time
  instead of 5.9%.
- A dependency or exposure indicator needs a documented source first
  (CLAUDE.md rule 7) and a new method version.

## Alternatives considered

- **A single 0–100 risk score per country.** Rejected: unweighted inputs from
  different sources, no outcome data to calibrate against, and it invites
  reading as a probability.
- **A forecasting model (e.g. Poisson regression, gradient boosting).**
  Rejected for now: no labelled outcomes beyond event counts, short history in
  most deployments, and the prompt rules out unsupported predictive claims.
- **Z-scores on raw counts.** Rejected: event counts are small and skewed, so
  normal approximations give misleading ranges near zero.
