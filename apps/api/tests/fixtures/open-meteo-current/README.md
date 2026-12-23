# Fixture: Open-Meteo current weather (`open-meteo-current`)

There is no recorded response yet. The machine that built this connector shares
its address with others, and Open-Meteo answered 429 (daily limit used up).
The unit test builds a SYNTHETIC answer in the documented format
(<https://open-meteo.com/en/docs>); its values are invented and are not weather.

Record a real one with `make record-fixtures`;
`tests/unit/connectors/test_recorded_contracts.py` then replays it.
