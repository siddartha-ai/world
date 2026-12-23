# Fixture: CISA Known Exploited Vulnerabilities (`cisa-kev`)

**Recorded real response** (ADR-0010), used by `tests/unit/connectors/test_cisa_kev.py`.

| File | Requested URL | Captured (UTC) | Checks |
|---|---|---|---|
| `kev.excerpt.json` | `https://raw.githubusercontent.com/cisagov/kev-data/develop/known_exploited_vulnerabilities.json` | 2026-12-23 18:30 | The downloaded file was 2,005,563 bytes, MD5 `507322c0f42618cad7b874ba4d2699ab`, catalog version 2026.12.22. **Excerpt**: 14 of its 1,863 entries, each unmodified: the 12 newest, the newest with known ransomware use, and CVE-2021-44228 |

The file keeps the catalog's own `count` (1863), so as recorded it is a truncated
catalog, which the connector must refuse. Tests of anything else set `count` to
the number of entries served.

The catalog is published by CISA under CC0 1.0.
