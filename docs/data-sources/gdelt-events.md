# GDELT 2.0 Event Database

| Field | Value |
|---|---|
| Owner / publisher | The GDELT Project |
| Homepage | <https://www.gdeltproject.org/> |
| Endpoint(s) used | `https://storage.googleapis.com/data.gdeltproject.org/gdeltv2/lastupdate.txt`, then `.../gdeltv2/<YYYYMMDDHHMMSS>.export.CSV.zip`. This is GDELT's own Cloud Storage bucket; `http://data.gdeltproject.org/` is its plain-HTTP alias, which our HTTPS-only client cannot use. With `TRANSLINGUAL` on, also `.../gdeltv2/lastupdate-translation.txt`, `<ts>.translation.export.CSV.zip` and `<ts>.translation.mentions.CSV.zip` (GDELT Translingual, same terms) |
| Domain / module | news-derived events (`modules/events/connectors/gdelt_events.py`), slug `gdelt-events` |
| License | GDELT terms of use: "unlimited and unrestricted use" for "any academic, commercial, or governmental use of any kind without fee" |
| Terms of use | <https://www.gdeltproject.org/about.html#termsofuse>. Reviewed 2026-12-18 |
| Storage permitted? | Yes |
| Redistribution / display permitted? | Yes: "You may redistribute, rehost, republish, and mirror any of the GDELT datasets in any form" |
| Attribution required | "any use or redistribution of the data must include a citation to the GDELT Project" and a link to <https://www.gdeltproject.org/>. WorldNexus shows "Event data from the GDELT Project (https://www.gdeltproject.org/)" |
| Authentication | None |
| Environment variables | `PROVIDER_GDELT_EVENTS_ENABLED`, `_MAX_FILES_PER_RUN` (1–96, default 4), `_TRANSLINGUAL` (default `false`), `_POLL_INTERVAL_SECONDS`, `_TIMEOUT_SECONDS`, `_MAX_RETRIES`, `_RATE_LIMITS` |
| Access model | `open` |
| Rate limits | None published for the files. WorldNexus budget: 10 requests a minute, 1,000 a day (a normal run is 2 requests, 5 with Translingual) |
| Polling interval | 15 minutes (GDELT publishes a new export every 15 minutes) |
| Raw payload retention | Indefinite for now (one export row per record, ingested rows only); a retention policy is a Phase 2 roadmap item |
| Source type (ADR-0027) | `aggregator`: GDELT codes events from other outlets' news coverage; its records are secondary reporting |
| Reviewed by / date | WorldNexus maintainers (Claude, for the project owner), 2026-12-18 |

## Why the Event Database and not the DOC 2.0 article API

The request was "GDELT for global news discovery". The DOC API returns article
lists (URL, title, date, domain) with no event location and no event type, so
turning an article into a canonical event would mean guessing both. The Event
Database is GDELT's own coding of news into located, typed events, each with the
URL of the article it came from, so every canonical field maps from a published
value. The article URL is kept as the record's `source_url` and as evidence.

## Mapping

- Each run reads `lastupdate.txt`, downloads the newest export (checking its size
  and MD5 against `lastupdate.txt`), and after a gap also the missed 15-minute files
  (newest first, up to `MAX_FILES_PER_RUN`; a missing older file is skipped).
- Rows must have the codebook's 61 columns or the whole file is refused.
- Only rows that map without guessing are ingested: CAMEO root 14 protest →
  `geopolitics/civil-unrest`; 163 embargo, boycott or sanctions → `geopolitics/sanctions`;
  19 fight and 20 unconventional mass violence → `geopolitics/armed-conflict`;
  18 assault → `geopolitics` with no subcategory. And only where GDELT located the
  action at city or region level (`ActionGeo_Type` 2–5); country-only points are not
  ingested (they would be country centroids). `ActionGeo_CountryCode` is FIPS 10-4,
  not ISO, and is kept as `attributes.action_geo_country_fips` only; enrichment takes
  the ISO country from the place name instead (ADR-0021).
- One raw record per row, keyed by `GLOBALEVENTID`, payload = the row with the
  codebook's column names. `source_url` = `SOURCEURL`; `published_at` = `DATEADDED` (UTC).
- `occurred_at` is `SQLDATE` at 00:00 UTC (GDELT codes the day only; stored as
  `occurred_at_precision: day`). Severity `unknown`; Goldstein scale, tone and
  mention counts are attributes, not severity.
- `Actor1CountryCode` / `Actor2CountryCode` (CAMEO, ISO alpha-3 for countries) are kept
  as `attributes.actor1_country_code` / `actor2_country_code` and normalized to ISO by
  enrichment; regional CAMEO codes (`AFR`, `EUR`…) stay unresolved.

## GDELT Translingual (optional, ADR-0039)

GDELT Translingual machine-translates news in 65 languages with its own engine
(`GT-<LANG> 1.0`) and codes events from the translations into the same 61-column
export, published every 15 minutes beside the English stream. With
`PROVIDER_GDELT_EVENTS_TRANSLINGUAL=true` each run also reads that stream:

- The translingual export is mapped exactly like the English one.
- The matching mentions file (16 columns) gives, for each mention,
  `MentionDocTranslationInfo`, e.g. `srclc:spa;eng:GT-SPA 1.0`. The row whose
  `MentionIdentifier` is the event's `SOURCEURL` names the language of the article
  the event was coded from. It is added to the raw payload under that column name
  (the published export row is otherwise unchanged) and becomes
  `attributes.source_language` (BCP 47, e.g. `es`) and
  `attributes.source_translation` (`GDELT GT-SPA 1.0`).
- The event description says the event was coded from a machine-translated
  article in that language. WorldNexus does not translate or alter the article:
  `source_url` and the evidence link point at the original. The event page shows
  "Reported in Spanish (machine-translated by GDELT GT-SPA 1.0 before coding)".
- Translingual rows have their own `GLOBALEVENTID`s and are grouped with English
  codings of the same event by the deduplication engine like any other row.

## Notes

- GDELT is machine-coded and noisy. The same real-world event is often coded
  several times from different articles under different ids. WorldNexus keeps each
  row as its own event and groups those describing the same event (same action,
  place and day, no conflicting actors) with the deterministic deduplication engine
  ([ADR-0021](../decisions/0021-enrichment-and-deduplication.md)).
- Events can be dated before the file they appear in (articles about past events).
- Recorded fixtures: `apps/api/tests/fixtures/gdelt-events/` (English stream captured
  2026-12-18, Translingual stream captured 2026-12-21).
