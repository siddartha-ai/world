# NVD critical vulnerabilities

| Field | Value |
|---|---|
| Owner / publisher | National Vulnerability Database (NVD), National Institute of Standards and Technology (NIST) |
| Homepage | <https://nvd.nist.gov/> |
| Endpoint(s) used | `https://services.nvd.nist.gov/rest/json/cves/2.0` ([documentation](https://nvd.nist.gov/developers/vulnerabilities)) |
| Domain / module | cyber events (`modules/events/connectors/nvd_cves.py`), slug `nvd-cves` |
| License | Public domain (US Government work) |
| Terms of use | <https://nvd.nist.gov/developers/terms-of-use>. The page needs JavaScript and could not be opened during the review of 2026-12-23, so this row is from knowledge of the published terms and **should be confirmed in a browser**: show the notice below, and do not use the NVD name to imply endorsement |
| Storage permitted? | Yes |
| Redistribution / display permitted? | Yes |
| Attribution required | "This product uses the NVD API but is not endorsed or certified by the NVD." Shown word for word wherever sources are credited |
| Authentication | None. A free key raises the limit; WorldNexus does not need one |
| Environment variables | `PROVIDER_NVD_CVES_ENABLED`, `_LOOKBACK_DAYS` (default 14), `_POLL_INTERVAL_SECONDS`, `_TIMEOUT_SECONDS`, `_MAX_RETRIES`, `_RATE_LIMITS` |
| Access model | `open` |
| Rate limits | 5 requests in a rolling 30 seconds without a key. WorldNexus budget: 4 in 30 seconds, 100 a day (a run is one request) |
| Polling interval | 2 hours, the interval NVD recommends as a minimum (from the same unconfirmed reading) |
| Raw payload retention | Indefinite for now, one CVE per record |
| Source type (ADR-0027) | `official` |
| Reviewed by / date | WorldNexus maintainers (Claude, for the project owner), 2026-12-23 |

## Mapping

- **Which CVEs:** published in the last `LOOKBACK_DAYS` days with a CVSS v3 rating of
  "critical" (9.0 or more). Every run reads the whole period, because ratings often
  arrive days after publication. An answer that lists fewer entries than its own
  total is refused.
- Each → `cybersecurity/vulnerability`, dated when it was published, titled with the
  first sentence of its description. A CVE that is later rejected is retracted.
- **Severity level "unknown", CVSS score as the native value.** The score rates the
  flaw, not something that happened, and there are about five critical ones a day.
  The description says who gave the score, which is often the reporter, not NVD.
- No location and no country.
- `cve:<id>` is a cross-reference shared with [CISA's catalog](cisa-kev.md).

## Limits

- CVEs rated only on the CVSS 4.0 or 2.0 scale are missed.
- A CVE says that a flaw is known, not that anyone exploits it; for that see CISA's
  catalog.
