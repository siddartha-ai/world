# Fixture: GDACS disaster alerts (`gdacs-alerts`)

**Recorded real response** (ADR-0010), used by `tests/unit/connectors/test_gdacs_alerts.py`.

| File | Requested URL | Captured (UTC) | Checks |
|---|---|---|---|
| `rss.excerpt.xml` | `https://www.gdacs.org/xml/rss.xml` | 2026-12-23 22:58 | The downloaded file was 718,381 bytes, MD5 `41321c4870d951a0cd883900b977f968`. **Excerpt**: the channel's header and 7 of its 234 items, each unmodified: a cyclone, a flood, an earthquake, two droughts (green and orange) and two forest fires (current and over) |

Copyright European Union, reuse allowed with credit to GDACS (CC BY 4.0, as each
item's own `acknowledgements` field says).
