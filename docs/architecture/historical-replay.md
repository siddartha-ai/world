# Historical event replay

Replay how recorded events unfolded over a period, by occurrence time, at
`/replay`. Decision record: [ADR-0033](../decisions/0033-historical-replay.md).

## API

| Endpoint | Purpose |
|---|---|
| `GET /api/v1/events/timeline?start=&end=` | Event density per time bucket for `[start, end)`, with per-category counts and source coverage |
| `GET /api/v1/events/export?...` | Filtered records as CSV (streamed, oldest first, at most 10,000 rows) |
| `GET /api/v1/events/points?start=&end=` | Map points for one step (existing, at most 2,000) |
| `GET /api/v1/events?start=&end=&sort=oldest` | Event list for one step (existing, keyset cursor) |

All accept the events list filters: `q`, `category`, `country`, `severity`,
`source`, `bbox`. Timeline also takes `bucket_seconds` (3,600 to 2,678,400);
without it the size is picked from 1 h, 3 h, 6 h, 12 h, 1 day or 7 days to
give about 240 buckets. More than 1,000 buckets returns 422
`invalid_timeline`.

Timeline response (`EventTimeline`): `start`, `end`, `bucket_seconds`,
`total`, `by_category`, `buckets[]` (`start`, `end`, `total`,
`by_category`, `coverage`), `earliest_event_at` and `latest_event_at` for the
filters regardless of period, and `sources[]` with merged polling windows.

### Coverage

| Value | Meaning |
|---|---|
| `covered` | The bucket lies entirely inside the polling window of a finished ingestion run |
| `partial` | Polling windows cover part of it |
| `not_covered` | No recorded polling window overlaps it |
| `unknown` | Not fully covered, and some source has a later finished run that recorded no window (first runs before 2026-12-22) |

Polling windows come from `sources_ingestion_run.window_start/window_end`
of succeeded and partial runs (`sources.ingestion_coverage`). A run records only
the period the source's answer reached back to (`covers_from`,
[providers.md](../providers.md)): after three days without a worker, GDELT
catches up on its newest files and the USGS daily feed holds one day, so the
rest of those three days stays `not_covered`.

### Export

Columns: id, title, category, subcategory, severity, status, occurred_at,
occurred_until, published_at, last_updated_at, country_code,
country_method, lat, lon, place_name, source, source_url, license,
attribution. Headers: `X-Total-Count` (matching records), `X-Export-Truncated`
(`true` past 10,000). Formula-like cells are prefixed with `'`.

## Page

- URL state: `start`, `end` (UTC), `cat` (repeatable), `country`, `speed`
  (1, 2, 4, 8 steps a second), `trail` (`cumulative`; default this step only).
  Default period: the last 7 days.
- Density chart: stacked bars per category, a band under every step that is
  not fully covered (warning colour for no or partial polling, muted for
  unknown), a playhead, click to seek.
- Controls: previous, play/pause, next, a keyboard-operable position slider.
  Playback stops at the last step.
- Map: the globe with the step's points (or everything up to the step),
  clustered as on the overview and lit as the sun stood at the end of the
  step; a list fallback without WebGL.
- Events in this step: occurred and published time side by side, a link to
  the event's relationships in the Impact Graph, and the event drawer.
- Compare: a second period's totals per category against the first, with the
  share of steps lacking full coverage in each.
- Export CSV of the current filters and period.

Code: `apps/api/src/worldnexus/modules/events/replay.py`,
`apps/web/src/features/replay/`.
