# Scenario Lab

Hypothetical what-if scenarios from small, deterministic, versioned models
([ADR-0032](../decisions/0032-scenario-lab.md)). Results are the arithmetic
consequence of the parameters a person sets. They are **not forecasts**, are
labelled hypothetical everywhere, and are stored apart from observations.

Code: `apps/api/src/worldnexus/modules/scenarios/` (engine, models, API) and
`apps/web/src/features/scenario-lab/` (pages, charts, exports).

## How a run works

1. Pick a model and a horizon (weeks or months, within the model's limits).
2. Every parameter has a **value** and a **plausible range** (low, high),
   each inside the parameter's allowed bounds. Missing parameters take the
   model's defaults, which are placeholders to show the mechanics.
3. The engine computes three **cases** over periods 0..horizon (period 0 is
   the no-shock baseline, so every change metric starts at 0):
   - *base*: the values;
   - *worst*: every parameter at the end of its range the model marks as
     unfavourable;
   - *best*: every parameter at the other end.
4. A **sensitivity table** varies one parameter at a time from low to high,
   others at their values, and records the headline metric's peak (the value
   furthest from zero). Rows are sorted by swing; a swing of 0 means the
   parameter does not affect the headline metric.
5. Results are rounded to six decimals. The input hash is SHA-256 over the
   canonical JSON of model key, version, horizon and every parameter's value
   and range; the results hash over the results.

Best and worst cases bound the model's output for the chosen ranges. They are
not probabilities or confidence intervals, and the UI says so.

## Models (version 1)

All values are percentages unless noted; `share` means the parameter divided
by 100.

| Model | Headline metric | Formulas |
|---|---|---|
| `oil_price_shock` (months) | Industry input costs | crude(t) rises linearly to `shock` over `ramp` months, then keeps `retention` of itself each month; fuel = crude × pass-through; industry cost = fuel × energy cost share; consumer prices = fuel × fuel CPI weight |
| `shipping_disruption` (weeks) | Imports not delivered | intensity 1 for `duration` weeks, then linear to 0 over `recovery` weeks; lost = capacity loss × intensity; freight = lost × elasticity; import cost = freight × freight cost share × route share; inventory (weeks of route supply) covers lost supply until exhausted, the rest × route share is undelivered |
| `electricity_price_increase` (months) | Industry total costs | price phases in, then keeps `retention`; use = max(-100%, price × elasticity); bill = (1+price)(1+use)−1; industry cost = bill × electricity share; output prices = cost × pass-through; absorbed = the rest |
| `industrial_disaster` (months) | Industry supply | regional loss = capacity lost × max(0, 1 − (t−1)/recovery); industry output lost = loss × region share; replaced = lost output × substitution once t ≥ 1 + lag; supply = −(lost − replaced); prices = −supply × price response |
| `trade_restriction` (months) | Industry input costs | shifted = substitution max × min(1, t/months) while a tariff or quota applies; remaining = import share × (1 − shifted); input cost = remaining × tariff × incidence + import share × shifted × premium; supply = −remaining × quota cut |

Each model's assumptions (no feedback, no policy response, linear
pass-through and so on) are returned by the API and shown with the results.
A change to any formula is a **new version**; versions are never edited, so
stored runs can be recomputed.

## Countries, industry and observations

Countries (up to four, ISO 3166-1 alpha-2) and an industry (from the
extractor's list) label a scenario. They do not change the numbers:
WorldNexus holds no cost, trade or price data to set parameters from. The
"Recorded observations" panel next to a scenario shows stored event counts for
the chosen countries over the last 365 days in the model's related
categories (from `GET /api/v1/countries/{code}/profile`), labelled as
observed data the model does not use.

## API

| Method and path | What it does |
|---|---|
| `GET /api/v1/scenarios/models` | Latest version of each model (parameters with bounds, defaults, ranges and direction; metrics; assumptions; formulas; related categories) and the industries list |
| `POST /api/v1/scenarios/run` | Compute a scenario, not stored. Body: `model_key`, optional `model_version`, `horizon`, `inputs` (`{key: {value, low, high}}`), `country_codes`, `industry`. Response has `hypothetical: true`, a disclaimer, the model spec, filled-in inputs, hashes and results |
| `POST /api/v1/scenarios` | Same body plus `name` (≤120) and `notes` (≤1000); computes and stores. 201. Limited per client IP by `SCENARIO_RATE_LIMIT_PER_MINUTE` (default 20, 0 = off) |
| `GET /api/v1/scenarios?limit=&cursor=` | Saved scenarios, newest first; `next_cursor` |
| `GET /api/v1/scenarios/{id}` | A stored run with `reproduced`: true if recomputing the stored inputs with the stored model version gives the stored results, false if not, null if that version no longer exists |

Errors: `scenario_model_not_found` (404), `invalid_scenario` (422: inputs out
of bounds or unordered, unknown parameter, horizon, unknown country or
industry), `scenario_not_found` (404), `rate_limited` (429).

## Page

- `/scenario-lab`: model cards and saved scenarios.
- `/scenario-lab/new/:model` (optionally `?from=<saved id>`): the form (value,
  low and high per parameter, grouped into shock and assumptions; horizon;
  countries; industry). Results recompute 300 ms after the last valid change;
  invalid fields are flagged and nothing is requested until they are fixed.
- `/scenario-lab/:id`: the stored inputs, a reproducibility badge and "Start
  from this".
- Results: "Hypothetical, not a forecast" banner; a line chart per metric
  (base line, best and worst dashed, shaded range); peak-by-case bars; a case
  comparison table (peak, its period, final value) for every metric; the
  sensitivity tornado; assumptions, formulas and input hash; exports as a
  Markdown report, CSV (long format with a `hypothetical` column; text cells
  that start with `=`, `+`, `-` or `@` are prefixed so spreadsheets do not run
  them) and the full JSON run.

## Tests

- `apps/api/tests/unit/scenarios/test_engine.py`: every model's formulas on
  worked examples, zero shocks give zero change, cases ordered on the
  headline metric, every model at its parameter bounds and horizon limits,
  input validation, sensitivity ranking, hashing and reproducibility.
- `apps/api/tests/integration/db/test_scenarios_api.py`: models, stateless
  runs, validation errors, save, reload, reproducibility (including tampered
  results), pagination and the save rate limit.
- `apps/web/src/features/scenario-lab/*.test.ts(x)`: drafts and validation,
  exports, chart ticks, pages (models, saved list, live results, invalid
  input, observations, saving, saved view, missing scenario).
