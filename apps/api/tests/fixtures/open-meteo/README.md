# Fixture: Open-Meteo forecast (`open-meteo`)

## `recorded/20261220T0359*Z/`: recorded real responses

Captured from `api.open-meteo.com` on 2026-12-20 with
`pytest tests/live --run-live --record-fixtures` (see each `capture.json`:
URL, time, size, SHA-256). They are replayed by
`tests/unit/connectors/test_recorded_contracts.py`. Record newer ones the same
way (`make record-fixtures`) when the source's format changes.

## `synthetic-forecast.json`: SYNTHETIC, not a recorded response

The sandbox that built this connector could not reach `api.open-meteo.com`
(its network allowlist refuses the host), so no real response could be
recorded. This file follows the documented forecast API JSON format
(<https://open-meteo.com/en/docs>) but every
value is invented and labelled: places are named `FIXTURE`, coordinates are in the ocean,
weather codes were chosen to cover each branch. It is not a forecast. It exists only to
exercise the parser, the normalizer and the pipeline.

Recorded real responses now exist (above), so this file is kept only for the
hand-written edge cases the unit tests need. Record more with:

```bash
make record-fixtures   # or: pytest tests/live --run-live --record-fixtures
```

Recorded captures land in `recorded/<timestamp>/` here, each with a
`capture.json` note (URL, parameters, time, size, SHA-256), and are replayed
by `tests/unit/connectors/test_recorded_contracts.py` automatically.
