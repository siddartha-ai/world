# ADR-0033: Historical event replay from stored events

- **Status:** Accepted
- **Date:** 2026-12-19
- **Deciders:** WorldNexus maintainers (requested by the project owner)

## Context

The project owner asked for a Historical Event Replay: an interactive
timeline with play/pause, date range, playback speed, category and country
filters, event density, geographic clustering, event details, relationship
exploration, comparison of two periods and export of filtered records. The
backend must use efficient date-based queries, indexes and cursor pagination
and must never load the whole dataset into the browser. The frontend must
keep the timeline in sync with the globe, show occurrence time apart from
publication time and handle data gaps transparently.

WorldNexus only knows about events its connected sources delivered while
they were polled. An empty hour on the timeline can mean "nothing happened"
or "no source was polled then"; presenting the second as the first would
misstate the record ([ADR-0010](0010-data-provenance.md)).

## Decision

1. **No new module, table or migration.** Replay is a read view over the
   `events` module. The existing indexes `ix_events_event_occurred_at` and
   `ix_events_event_category_occurred_at` serve every query.
2. **`GET /api/v1/events/timeline`** returns the event density for a
   required `[start, end)` period, with the same filters as the events list
   (text, categories, countries, severities, sources, bbox). Counts come from
   one `date_bin` aggregation grouped by bucket and top-level category; every
   bucket is returned, empty ones included. The bucket size is chosen from a
   fixed ladder (1 h, 3 h, 6 h, 12 h, 1 day, 7 days) to give about 240
   buckets, or requested with `bucket_seconds` (1 h to 31 days); more than
   1,000 buckets is a 422.
3. **Source coverage per bucket.** The `sources` module exposes
   `ingestion_coverage(start, end)`: the polling windows of succeeded and
   partial ingestion runs, clipped and merged per source. Each bucket is
   `covered` (fully inside a polling window), `partial`, `not_covered`, or
   `unknown` when a source has finished runs without a recorded window. The
   page marks every bucket that is not `covered` and explains why.
4. **The browser holds one step at a time.** The page asks the existing
   `/events/points` (at most 2,000 points) and `/events` (oldest first, 50 a
   page, keyset cursor) endpoints for the current step or, in cumulative
   mode, the period up to it. The density chart needs only the bucket
   counts. Playback advances the step index at 1, 2, 4 or 8 steps a second.
5. **Occurrence and publication time are separate fields.** Event summaries
   gain `published_at`, the origin record's publication time, shown next to
   `occurred_at`, or "No publication time from the source".
6. **`GET /api/v1/events/export`** streams the filtered records as CSV,
   oldest first, read in keyset pages of 500, capped at 10,000 rows
   (`X-Total-Count`, `X-Export-Truncated`). Cells starting with `=`, `+`,
   `-`, `@`, tab or carriage return are prefixed with `'` so spreadsheets do
   not run them as formulas. Every row carries its source, URL, licence and
   attribution.
7. **Comparison and relationships reuse what exists.** Comparing two periods
   is two timeline requests shown side by side per category, with the share
   of steps lacking full coverage. Relationship exploration links to the
   Global Impact Graph ([ADR-0031](0031-global-impact-graph.md)).

## Consequences

- Replay shows only what WorldNexus stored. Day-granular sources such as
  GDELT put all of a day's events in its first hour; the page says
  occurrence time is source-reported.
- Coverage is only as good as the run bookkeeping: runs that record no
  window make their periods `unknown`, not `covered`. Amended 2026-12-22:
  runs record the period the source's answer actually reached back to, not
  the period since the last run, and a run without a window makes only the
  time up to it `unknown`. Before, every source's first run had no window,
  so gaps never showed as `not_covered`, and a run after downtime claimed
  the whole gap.
- No new dependency, process or data store.

## Alternatives considered

- **Shipping every event in the period to the browser** and filtering
  there: rejected by the requirement and by memory limits.
- **A materialized hourly rollup table:** unnecessary at current volumes;
  `date_bin` over the indexed column is fast enough, and a rollup would add
  a refresh process. Revisit if timeline queries become slow.
- **Treating empty buckets as zero activity:** rejected; it hides polling
  gaps.
