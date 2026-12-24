# Risk indicators

> Status: implemented (ADR-0041), method version `risk-v1`. Code:
> `apps/api/src/worldnexus/modules/risk/`.

WorldNexus shows a small set of **descriptive** indicators per country and
event category. They say how the recent record compares with that country's
own recent past. They are **not forecasts**, not probabilities that anything
will happen, and there is no combined risk score.

## Inputs

| Input | Where it comes from |
|---|---|
| Event counts per country, category, source and window | Stored events (`events_event`), placed by `country_codes` (enrichment, ADR-0021). An event placed in two countries counts for both |
| Severity | CAP severity on each event (`minor` … `extreme`, or unknown) |
| World totals per category | All stored events in the window |
| Source coverage | Polling windows of successful ingestion runs (`sources_ingestion_run`, ADR-0033) and each source's first stored event |
| Dependency data | **None connected.** Reported as unavailable with the reason |

Windows end at the current hour (so results are stable within an hour) and are
7 or 30 days long. The baseline is the eight windows before the current one.

## Indicators

### Activity against the usual range

1. Take the counts of the eight previous windows that are *covered*: every
   source that contributed events was polled for at least 80% of the window.
   Before a source's first stored event, or its first recorded poll, it counts as
   not polled; a source that
   records no polling windows counts as unknown coverage (accepted, reported).
2. With fewer than four covered windows the state is `insufficient_history`.
   If the current window is not covered the state is `incomplete_coverage`.
3. Otherwise compute the smoothed mean *m* = (sum + 0.5) / *n* and the sample
   variance *v*. If *v* > *m* the counts are overdispersed and the range uses a
   negative binomial distribution with that mean and variance; otherwise a
   Poisson distribution with mean *m*.
4. The usual range is the 5th to 95th percentile of that distribution (a 90%
   range). The current count is `above_usual`, `within_usual` or
   `below_usual`. The ratio observed / *m* is shown for context.

The API returns the observed count, the baseline counts, the expected value,
the range, the distribution used, the number of windows used and the coverage,
so every result can be recomputed by hand.

### Severity mix

The share of rated events in the window that are `severe` or `extreme`, with a
90% Wilson score interval. With fewer than five rated events the state is
`too_few_rated` and no share is stated. Unrated events are counted separately.

### Concentration

The country's events in the category as a share of the world's events in that
category in the same window. It says where the stored record is concentrated,
which reflects source coverage as much as the world.

## Limitations

These are returned with every response and shown in the views:

- Indicators describe stored events only. They are not forecasts and not
  probabilities.
- Counts follow source coverage. A source that reports more about some
  countries makes them look more active. GDELT counts news coverage, not
  incidents.
- The usual range comes from the previous eight windows. A long-term trend or a
  newly connected source shifts it.
- Windows polled for less than 80% of the time are left out. When a source
  records no polling windows, coverage is unknown. A run after downtime counts
  only for the period its answer reached back to.
- Events placed in several countries count for each of them.
- There is no combined score.
- No dependency indicator exists, because no connected source provides trade,
  energy or supply-chain data.

## Evaluation

Question: when the method says a window is within the usual range, how often
was the next window really inside it? A well-calibrated 90% range should
contain about 90% of next windows, with about 5% above and 5% below. Because
counts are discrete, a range must contain *at least* 90%, so the share inside
is expected to be a little higher.

**Data.** The USGS FDSN event catalogue for M5.5+ earthquakes from
2016-01-01 to 2026-01-01 (4,582 events), fetched once and stored unchanged in
`apps/api/tests/fixtures/risk_eval/` with a capture note. Events are grouped
by the region after the last comma of the USGS place name (for example
"Japan", "Indonesia"); regions with at least 30 events are tested. Every window
from the ninth onward is predicted from the eight before it.

**Results** (`make risk ARGS="evaluate --window-days N"`):

| Window | Regions | Windows tested | Inside range | Above range | Below range | Poisson-only inside | Poisson-only above |
|---|---|---|---|---|---|---|---|
| 7 days | 33 | 16,929 | 98.3% | 1.7% | 0.0% | 98.0% | 1.9% |
| 30 days | 32 | 3,616 | 95.4% | 4.5% | 0.1% | 94.0% | 5.1% |
| 90 days | 32 | 1,024 | 93.1% | 5.9% | 1.1% | 88.6% | 7.1% |

**Reading.**

- The ranges are slightly conservative: more than 90% of next windows fall
  inside. "Above usual" is therefore rare and not a hair trigger.
- Short windows are dominated by zeros, so the lower bound is often 0 and
  "below usual" almost never happens. A 7-day "within usual" says little.
- The overdispersion switch matters for long windows: aftershock sequences make
  earthquake counts bursty, and a Poisson-only range is too narrow (7.1% above
  for 90-day windows, against 5.9%).
- This is one hazard type with a complete, instrument-based catalogue. News
  derived categories (GDELT) are noisier and change with media attention, so
  the same method will flag more windows there. That has not been measured,
  because no labelled multi-year news-event record is stored.

`make risk ARGS="evaluate --database --windows 52"` runs the same backtest on
the deployment's own stored events; with little history it reports that no
series has enough windows.

## API

`GET /api/v1/risk/countries/{code}?window_days=30` and
`GET /api/v1/risk/overview?window_days=30` (7 or 30). See
[public-api.md](../api/public-api.md). Responses carry `method_version`; a
change to the method changes the version.

## Views

- Country profile (desktop `/countries/:code`, mobile `/m/countries/:code`):
  "Risk indicators" card with a 7/30-day toggle, one row per category with the
  state, a sentence explaining the numbers, the severity share and interval,
  the concentration, the sources, the dependencies note and the limitations.
- Countries page: "Unusual activity" card listing pairs above their usual range
  over 30 days, with how many pairs were compared.
