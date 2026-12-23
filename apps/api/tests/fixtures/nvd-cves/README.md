# Fixture: NVD critical vulnerabilities (`nvd-cves`)

**Recorded real response** (ADR-0010), used by `tests/unit/connectors/test_nvd_cves.py`.

| File | Requested URL | Captured (UTC) | Checks |
|---|---|---|---|
| `critical.excerpt.json` | `https://services.nvd.nist.gov/rest/json/cves/2.0` with `cvssV3Severity=CRITICAL` and about three and a half days of `pubStartDate`/`pubEndDate` | 2026-12-23 22:58 | The downloaded file was 136,034 bytes, MD5 `3747527728cb75105219d6174c2cd9f4`. **Excerpt**: 5 of its 36 entries, each unmodified: the four shortest and CVE-2026-156256 |

The file keeps the API's own `totalResults` (36), so as recorded it is an
incomplete answer, which the connector must refuse. Tests of anything else set
it to the number of entries served.

US Government work, public domain. This product uses the NVD API but is not
endorsed or certified by the NVD.
