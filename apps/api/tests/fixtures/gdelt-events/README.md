# Fixture: GDELT 2.0 Event Database (`gdelt-events`)

**Recorded real responses** (ADR-0010), used by the connector contract tests
in `tests/unit/connectors/test_gdelt_events.py` and the pipeline tests.
Not modified in any way (the one excerpt is marked).

| File | Requested URL | Captured (UTC) | Checks |
|---|---|---|---|
| `lastupdate.txt` | `https://storage.googleapis.com/data.gdeltproject.org/gdeltv2/lastupdate.txt` | 2026-12-18 07:26:16 (`Date` header) | 319 bytes |
| `lastupdate-translation.txt` | `https://storage.googleapis.com/data.gdeltproject.org/gdeltv2/lastupdate-translation.txt` | 2026-12-21 07:13:29 (`Date` header) | 355 bytes |
| `20261221070000.translation.export.CSV.zip` | `https://storage.googleapis.com/data.gdeltproject.org/gdeltv2/20261221070000.translation.export.CSV.zip` | 2026-12-21 07:13 | 48,505 bytes, MD5 `ff9150d3767104d6904c77026771178a` as listed in `lastupdate-translation.txt`; 611 rows of 61 columns |
| `20261221070000.translation.mentions.CSV.zip` | `https://storage.googleapis.com/data.gdeltproject.org/gdeltv2/20261221070000.translation.mentions.CSV.zip` | 2026-12-21 07:13 | 47,505 bytes, MD5 `b25390059716a21dcbc96a3940d10abe` as listed; 855 mention rows of 16 columns with `MentionDocTranslationInfo` |
| `20261218073000.export.CSV.zip` | `https://storage.googleapis.com/data.gdeltproject.org/gdeltv2/20261218073000.export.CSV.zip` | 2026-12-18 07:26 | 51,053 bytes, MD5 `f4ec8bd14ca35cef3089b6bfc61626ad` as listed in `lastupdate.txt`; 778 rows of 61 columns |
| `20261218073000.gkg.excerpt.csv` | `https://storage.googleapis.com/data.gdeltproject.org/gdeltv2/20261218073000.gkg.csv.zip` | 2026-12-22 12:31 | The downloaded file was 2,837,472 bytes, MD5 `48b0369b5927fc683b504e7f7aee7fb6` as listed in `lastupdate.txt`. **Excerpt**: 20 of its rows, each unmodified, unzipped: the articles behind the export rows the connector keeps, and five articles that carry one site-wide video player |

Captured with `curl` from the sandbox that built the connector. The
`translation.*` files are GDELT Translingual (ADR-0039), used by
`tests/unit/connectors/test_gdelt_translingual.py`; they contain article URLs
and actor names from non-English news as published. The files are
the GDELT Project's published data, redistributed under the GDELT terms of use
(unlimited and unrestricted use and redistribution, with a citation of the
GDELT Project and a link to <https://www.gdeltproject.org/>). The rows are
machine-coded from news articles and name public actors and article URLs; they
are kept as published.
