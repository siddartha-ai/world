# Fixture: Open-Meteo forecast (`open-meteo`)

## `synthetic-forecast.json`: SYNTHETIC, not a recorded response

The sandbox that built this connector could not reach `api.open-meteo.com`
(its network allowlist refuses the host), so no real response could be
recorded. This file follows the documented forecast API JSON format
(<https://open-meteo.com/en/docs>) but every
value is invented and labelled: places are named `FIXTURE`, coordinates are in the ocean,
weather codes were chosen to cover each branch. It is not a forecast. It exists only to
exercise the parser, the normalizer and the pipeline.

This is an open exception to the CLAUDE.md rule that connector fixtures are
recorded real responses (tracked in ADR-0020). Close it by recording real
responses:

```bash
make record-fixtures   # or: pytest tests/live --run-live --record-fixtures
```

Recorded captures land in `recorded/<timestamp>/` here, each with a
`capture.json` note (URL, parameters, time, size, SHA-256), and are replayed
by `tests/unit/connectors/test_recorded_contracts.py` automatically.
