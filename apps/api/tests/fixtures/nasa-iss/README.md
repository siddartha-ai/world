# Fixture: `nasa-iss`

`recorded/` holds a real response from `nasa-public-data.s3.amazonaws.com`
(NASA's predicted space station trajectory, the whole file), captured on
2026-12-23 with `pytest tests/live --run-live --record-fixtures`. Each
`capture.json` notes the URL, time, size and SHA-256. It is replayed by
`tests/unit/connectors/test_recorded_contracts.py` and used by `tests/unit/live_layers`.
