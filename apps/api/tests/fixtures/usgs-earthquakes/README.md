# Fixture: USGS earthquakes (`usgs-earthquakes`)

## `recorded/20261220T0359*Z/`: recorded real responses

Captured from `earthquake.usgs.gov` on 2026-12-20 with
`pytest tests/live --run-live --record-fixtures` (see each `capture.json`:
URL, time, size, SHA-256). They are replayed by
`tests/unit/connectors/test_recorded_contracts.py`. Record newer ones the same
way (`make record-fixtures`) when the source's format changes.

## `synthetic-feed.json`: SYNTHETIC, not a recorded response

The sandbox that built this connector could not reach `earthquake.usgs.gov`
(its network allowlist refuses the host), so no real response could be
recorded. This file follows the documented GeoJSON summary format
(<https://earthquake.usgs.gov/earthquakes/feed/v1.0/geojson.php>) but every
value is invented and labelled: ids start with `fx`, places say `FIXTURE`,
URLs are on `example.org`. It describes no real earthquake. It exists only to
exercise the parser, the normalizer and the pipeline.

Recorded real responses now exist (above), so this file is kept only for the
hand-written edge cases the unit tests need. Record more with:

```bash
make record-fixtures   # or: pytest tests/live --run-live --record-fixtures
```

Recorded captures land in `recorded/<timestamp>/` here, each with a
`capture.json` note (URL, parameters, time, size, SHA-256), and are replayed
by `tests/unit/connectors/test_recorded_contracts.py` automatically.
