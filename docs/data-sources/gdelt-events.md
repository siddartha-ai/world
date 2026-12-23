# GDELT 2.0 Event Database

| Field | Value |
|---|---|
| Owner / publisher | The GDELT Project |
| Homepage | <https://www.gdeltproject.org/> |
| Endpoint(s) used | `https://storage.googleapis.com/data.gdeltproject.org/gdeltv2/lastupdate.txt`, then `.../gdeltv2/<YYYYMMDDHHMMSS>.export.CSV.zip`. This is GDELT's own Cloud Storage bucket; `http://data.gdeltproject.org/` is its plain-HTTP alias, which our HTTPS-only client cannot use. With `TRANSLINGUAL` on, also `.../gdeltv2/lastupdate-translation.txt`, `<ts>.translation.export.CSV.zip` and `<ts>.translation.mentions.CSV.zip` (GDELT Translingual, same terms). With `HEADLINES` or `VIDEO_LINKS` on (both are by default), also `<ts>.gkg.csv.zip` (Global Knowledge Graph, same terms) |
| Domain / module | news-derived events (`modules/events/connectors/gdelt_events.py`), slug `gdelt-events` |
| License | GDELT terms of use: "unlimited and unrestricted use" for "any academic, commercial, or governmental use of any kind without fee" |
| Terms of use | <https://www.gdeltproject.org/about.html#termsofuse>. Reviewed 2026-12-18 |
| Storage permitted? | Yes |
| Redistribution / display permitted? | Yes: "You may redistribute, rehost, republish, and mirror any of the GDELT datasets in any form" |
| Attribution required | "any use or redistribution of the data must include a citation to the GDELT Project" and a link to <https://www.gdeltproject.org/>. WorldNexus shows "Event data from the GDELT Project (https://www.gdeltproject.org/)" |
| Authentication | None |
| Environment variables | `PROVIDER_GDELT_EVENTS_ENABLED`, `_MAX_FILES_PER_RUN` (1–96, default 4), `_TRANSLINGUAL` (default `false`), `_HEADLINES` (default `true`), `_VIDEO_LINKS` (default `true`), `_POLL_INTERVAL_SECONDS`, `_TIMEOUT_SECONDS`, `_MAX_RETRIES`, `_RATE_LIMITS` |
| Access model | `open` |
| Rate limits | None published for the files. WorldNexus budget: 10 requests a minute, 1,000 a day (a normal run is 3 requests, 6 with Translingual) |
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
  `occurred_at_precision: day`, returned as `occurred_on_day_only`, so the UI shows no time). Severity `unknown`; Goldstein scale, tone and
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

## Article headlines (`HEADLINES`)

An export row says only "CAMEO 190, POLICE, Hyderabad". What the article is about
is in GDELT's Global Knowledge Graph (GKG 2.1), published every 15 minutes beside
the export (3 to 6 MB zipped), which lists each article's title (`PAGE_TITLE` in
`V2EXTRASXML`) and site (`V2SOURCECOMMONNAME`). After the events are read, the run
reads the GKG file of each export that gave records, once for headlines and videos:

- Rows are matched to events by exact article URL (`V2DOCUMENTIDENTIFIER` =
  `SOURCEURL`). English stream only. In the file of 2026-12-23 18:30 UTC, all 60
  events the connector keeps had a title.
- Both values are added to the raw payload as published. The title becomes
  `attributes.article_headline` with HTML entities decoded and whitespace
  collapsed, cut at 300 characters; the site becomes `attributes.article_publisher`.
  A one-word title ("Deadline") is a site name and is dropped.
- `GET /api/v1/events` and `/events/{id}` return them as `article`. They also name
  the evidence link, and the headline is quoted in the description, so text search
  and the intelligence pipeline read it.
- The event's `title` stays GDELT's coding ("Fight in …"), which is often wrong: in
  that same file a forecast of a Christmas storm was coded as a fight in Vermont.
  The UI therefore leads with the headline and says that the coding is automatic.
- Titles are part of GDELT's dataset, under its terms. The articles are not:
  WorldNexus never fetches, stores or shows their text, and links to the publisher.
- The file is optional: if it is missing, broken or slow, the failure is logged and
  the events are stored without these details. Events stored before this was added
  have no headline.

## Article videos (`VIDEO_LINKS`)

GDELT's Global Knowledge Graph (GKG 2.1) lists, for each article it read, the
YouTube, Dailymotion and Vimeo URLs found in it (`V2SOCIALVIDEOEMBEDS`),
in the same file and matched the same way:

- Only addresses of a single video count (`events/videos.py`); channel links,
  playlists, thumbnails, player scripts and fragments are dropped. At most 5 a
  record.
- A video on more than 2 articles of one file is a site-wide player and is
  dropped. In the files checked on 2026-12-22 one news network had the same four
  videos on every page. A site-wide player seen on only one or two articles in a
  file still gets through, so the page says a video may be about something else.
- The kept entries are added to the raw payload as `V2SOCIALVIDEOEMBEDS` and the
  videos' public pages become `attributes.article_videos`, returned as
  `article_videos` by `GET /api/v1/events/{id}`. They are links the article
  chose, **not evidence** for the event, and are never used in enrichment,
  verification or deduplication.
- WorldNexus stores and shows links only. It never downloads, embeds or plays a
  video, so opening an event contacts no video site.

Most articles embed no single video, so most events have no such link. The event
page also offers Google Videos and YouTube *searches* for every event; those are
built in the browser from the title and date and are labelled as unchecked.

## Notes

- GDELT is machine-coded and noisy. The same real-world event is often coded
  several times from different articles under different ids. WorldNexus keeps each
  row as its own event and groups those describing the same event (same action,
  place and day, no conflicting actors) with the deterministic deduplication engine
  ([ADR-0021](../decisions/0021-enrichment-and-deduplication.md)).
- Events can be dated before the file they appear in (articles about past events).
- Recorded fixtures: `apps/api/tests/fixtures/gdelt-events/` (English stream captured
  2026-12-18, Translingual stream captured 2026-12-21).
