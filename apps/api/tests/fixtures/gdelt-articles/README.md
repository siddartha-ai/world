# Fixture: GDELT Global Knowledge Graph (`gdelt-articles`)

**Recorded real response** (ADR-0010), used by `tests/unit/news`, the headline API
tests in `tests/integration/db/test_news.py` and the end-to-end seed.

| File | Requested URL | Captured (UTC) | Checks |
|---|---|---|---|
| `20261218073000.gkg.excerpt.csv.zip` | `https://storage.googleapis.com/data.gdeltproject.org/gdeltv2/20261218073000.gkg.csv.zip` | 2026-12-23 18:40 | The downloaded file was 2,837,472 bytes, MD5 `48b0369b5927fc683b504e7f7aee7fb6` as listed in `../gdelt-events/lastupdate.txt`. **Excerpt**: 37 of its 704 rows, each unmodified and in the original order, zipped again under the original member name |

The rows are articles the topic rule lists (up to seven per topic, with every copy
of three syndicated headlines) and five it does not. Tests serve the excerpt with
a `lastupdate.txt` line that states the excerpt's own size and MD5, because the
connector checks both.

The file is the GDELT Project's published data, redistributed under its terms of
use (unlimited and unrestricted use and redistribution, with a citation of the
GDELT Project and a link to <https://www.gdeltproject.org/>). The headlines are
the outlets' own; no article text is included.
