# Fixture: `noaa-aurora`

`recorded/` holds a real response from `services.swpc.noaa.gov`
(NOAA's aurora forecast, the whole grid), captured on
2026-12-23 with `pytest tests/live --run-live --record-fixtures`. Each
`capture.json` notes the URL, time, size and SHA-256. It is replayed by
`tests/unit/connectors/test_recorded_contracts.py` and used by `tests/unit/live_layers`.
