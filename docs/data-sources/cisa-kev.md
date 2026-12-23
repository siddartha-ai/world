# CISA Known Exploited Vulnerabilities (KEV) catalog

| Field | Value |
|---|---|
| Owner / publisher | U.S. Cybersecurity and Infrastructure Security Agency (CISA) |
| Homepage | <https://www.cisa.gov/known-exploited-vulnerabilities-catalog> |
| Endpoint(s) used | `https://raw.githubusercontent.com/cisagov/kev-data/develop/known_exploited_vulnerabilities.json`, CISA's own mirror of the catalog ([cisagov/kev-data](https://github.com/cisagov/kev-data)), updated within minutes of cisa.gov according to its README |
| Domain / module | cyber events (`modules/events/connectors/cisa_kev.py`), slug `cisa-kev` |
| License | [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) ([LICENSE](https://github.com/cisagov/kev-data/blob/develop/LICENSE) of the mirror; "identical to the licensing found at" cisa.gov) |
| Terms of use | Same file, reviewed 2026-12-23: the CISA logo and DHS seal may not be used, nor an endorsement implied; third-party links in the catalog have their own terms |
| Storage permitted? | Yes |
| Redistribution / display permitted? | Yes |
| Attribution required | None (CC0). WorldNexus shows "Known Exploited Vulnerabilities catalog: CISA" |
| Authentication | None |
| Environment variables | `PROVIDER_CISA_KEV_ENABLED`, `_MAX_AGE_DAYS` (default 365), `_POLL_INTERVAL_SECONDS`, `_TIMEOUT_SECONDS`, `_MAX_RETRIES`, `_RATE_LIMITS` |
| Access model | `open` |
| Rate limits | None published for the file. WorldNexus budget: 5 requests a minute, 100 a day (a run is one request of about 2 MB) |
| Polling interval | 6 hours. CISA updates the catalog on US business days |
| Raw payload retention | Indefinite for now, one catalog entry per record |
| Source type (ADR-0027) | `official`: a government agency's own catalog |
| Reviewed by / date | WorldNexus maintainers (Claude, for the project owner), 2026-12-23 |

## Mapping

- One record per catalog entry, keyed by CVE id, added within `MAX_AGE_DAYS`. A
  file whose `count` differs from its number of entries is refused as truncated.
- Each entry → `cybersecurity/vulnerability`, status `active`, titled
  `CVE-…: <vulnerabilityName>`. The description holds CISA's short description and
  required action, and says so when CISA knows of use in ransomware campaigns.
- `occurred_at` is `dateAdded`: the day CISA listed it, not the day exploitation
  began, which the catalog does not say (`occurred_at_precision: day`).
- **No severity and no location**: the catalog gives neither, so events show
  "Unknown" and never appear on the globe.
- Evidence links to the CVE's page in the National Vulnerability Database.

## Notes

- Only vulnerabilities CISA has confirmed as exploited are listed, a small share of
  all published ones.
- The due date applies to US federal agencies.
- The catalog reaches back to 2021, but a first run claims only one day of polling
  coverage, so other sources' gaps do not look covered in the replay (ADR-0033).
