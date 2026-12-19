# ADR-0032: Scenario Lab with deterministic, versioned models

- **Status:** Accepted
- **Date:** 2026-12-19
- **Deciders:** WorldNexus maintainers (requested by the project owner)

## Context

The project owner asked for a Scenario Lab "to let users explore hypothetical
global scenarios using transparent models", starting with a crude oil price
shock, a shipping route disruption, an electricity price increase, a natural
disaster affecting an industrial region and a trade restriction affecting a
selected industry. Features: scenario creation, baseline configuration, shock
magnitude, time horizon, geographic and industry selection, model
assumptions, sensitivity analysis, best/base/worst cases, comparison charts
and an exportable report. Requirements: "implement deterministic simulation
models first; keep scenario parameters separate from source observations;
store model versions; record assumptions; use historical data where
available; show uncertainty ranges when justified; make simulations
reproducible; clearly identify hypothetical outcomes. Do not present
simulated results as real-world forecasts."

[ADR-0010](0010-data-provenance.md) forbids inventing or simulating *live
data*. A scenario is not live data: it is the arithmetic consequence of
assumptions a person types in. The risk ADR-0010 guards against is a
simulated number being mistaken for an observation. WorldNexus stores events
from sources; it holds no prices, trade flows, cost structures or capacity
data that could calibrate economic models.

## Decision

1. **A new `scenarios` module** (`modules/scenarios/`) owns the engine, the
   models and one table. Scenario results are model output, never
   observations: the table has no foreign key to source records or events,
   no other module reads it, and nothing in the event, analysis or country
   views shows scenario numbers.
2. **Deterministic models only.** Each model is a pure function from
   parameter values and a horizon (weeks or months) to one series per metric:
   percent change from a no-shock baseline, period 0 being the baseline. No
   randomness, no clock, no database reads. Five models, version 1:
   `oil_price_shock`, `shipping_disruption`, `electricity_price_increase`,
   `industrial_disaster`, `trade_restriction`. Formulas are a few lines each,
   listed in the API and UI next to the results.
3. **Every parameter has bounds, a default and a plausible range** (low,
   high) and a declared unfavourable direction. Defaults are placeholders that
   show the mechanics and are labelled as such, not estimates.
4. **Cases and uncertainty come from the person's ranges.** Base uses the
   values; worst puts every parameter at its unfavourable end and best at its
   favourable end; a one-at-a-time sensitivity (tornado) table varies each
   parameter across its range for the headline metric. The UI shades best to
   worst as a range, stating it is not a confidence interval. No
   probabilities are shown, because nothing justifies them.
5. **Versioned and reproducible.** Models are registered by (key, version);
   a changed formula is a new version, never an edit. A saved scenario
   (`scenarios_scenario`) stores the model key and version, a snapshot of the
   model's parameters, assumptions and formulas, the horizon, every
   parameter's value and range, countries and industry, the results and
   SHA-256 hashes of the inputs and results. Reopening recomputes the stored
   inputs with the stored version and reports `reproduced` (true, false, or
   null if that version is gone). Results are rounded to six decimals so the
   comparison is exact. Rows are immutable.
6. **Clearly hypothetical.** Every run response carries `hypothetical: true`
   and a disclaimer; every results view opens with "Hypothetical, not a
   forecast"; exports repeat it (the CSV has a `hypothetical` column, file
   names end in `-hypothetical`).
7. **Countries and industry label a scenario; they do not change its
   numbers.** Countries are checked against `geo`, industries against the
   extractor's list (`INDUSTRY_NAMES`, now exported by `analysis`). Next to
   the model, a "Recorded observations" panel shows stored event counts for
   the chosen countries in the model's related categories, from the country
   profile API, labelled as observed data the model does not use. That is
   the "historical data where available": WorldNexus has none that could set
   a parameter, and the UI says so.
8. **API:** `GET /api/v1/scenarios/models` (models and industries),
   `POST /api/v1/scenarios/run` (compute, not stored), `POST /api/v1/scenarios`
   (save; per-IP limit `SCENARIO_RATE_LIMIT_PER_MINUTE`, default 20),
   `GET /api/v1/scenarios` (newest first, cursor = last UUIDv7 id) and
   `GET /api/v1/scenarios/{id}`. The per-minute Redis limiter used by the
   analyst moved to `api/rate_limit.py` so both share it.
9. **Frontend** `features/scenario-lab` at `/scenario-lab` (model cards and
   saved list), `/scenario-lab/new/:model` (form with value and range per
   parameter, horizon, countries, industry; debounced live results) and
   `/scenario-lab/:id` (stored run with its reproducibility check and "start
   from this"). Hand-written SVG charts (line with best-to-worst band, case
   bars, tornado) and Markdown, CSV and JSON exports generated in the browser.
   No new dependency.

## Consequences

- People can explore mechanics and the effect of their own assumptions with
  every number traceable to a formula and an input.
- The models are deliberately simple (linear pass-through, no feedback,
  substitution or policy response); their assumptions say so. They can be
  replaced by richer versions without breaking stored runs.
- Saved scenarios are visible to everyone using an instance until accounts
  exist (identity, Phase 8).
- No calibration: when market or trade data sources arrive (Phase 5), a new
  model version can take defaults from them, with provenance.

## Alternatives considered

- **Monte Carlo simulation with probability bands:** the prompt asks for
  deterministic models first, and with no data the distributions would be
  invented.
- **Defaults from "typical" published figures:** would put unsourced numbers
  in front of users as if they were estimates.
- **Computing in the browser:** duplicates the models in two languages and
  makes stored runs harder to reproduce; the API runs in milliseconds.
- **Storing scenarios in `analysis`:** that module holds derived content about
  observations; scenarios are not about observations and must not mix with
  them.
