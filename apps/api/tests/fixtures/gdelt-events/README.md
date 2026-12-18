# Fixture: GDELT 2.0 Event Database (`gdelt-events`)

**Recorded real responses** (ADR-0010), used by the connector contract tests
in `tests/unit/connectors/test_gdelt_events.py` and the pipeline tests.
Not modified in any way.

| File | Requested URL | Captured (UTC) | Checks |
|---|---|---|---|
| `lastupdate.txt` | `https://storage.googleapis.com/data.gdeltproject.org/gdeltv2/lastupdate.txt` | 2026-12-18 07:26:16 (`Date` header) | 319 bytes |
| `20261218073000.export.CSV.zip` | `https://storage.googleapis.com/data.gdeltproject.org/gdeltv2/20261218073000.export.CSV.zip` | 2026-12-18 07:26 | 51,053 bytes, MD5 `f4ec8bd14ca35cef3089b6bfc61626ad` as listed in `lastupdate.txt`; 778 rows of 61 columns |

Captured with `curl` from the sandbox that built the connector. The files are
the GDELT Project's published data, redistributed under the GDELT terms of use
(unlimited and unrestricted use and redistribution, with a citation of the
GDELT Project and a link to <https://www.gdeltproject.org/>). The rows are
machine-coded from news articles and name public actors and article URLs; they
are kept as published.
