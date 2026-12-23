# GDELT news headlines (Global Knowledge Graph)

| Field | Value |
|---|---|
| Owner / publisher | The GDELT Project |
| Homepage | <https://www.gdeltproject.org/> |
| Endpoint(s) used | `https://storage.googleapis.com/data.gdeltproject.org/gdeltv2/lastupdate.txt`, then `.../gdeltv2/<YYYYMMDDHHMMSS>.gkg.csv.zip` (GDELT's own Cloud Storage bucket) |
| Domain / module | news (`modules/news/connectors/gdelt_articles.py`), slug `gdelt-articles` |
| License | GDELT terms of use: "unlimited and unrestricted use" for "any academic, commercial, or governmental use of any kind without fee" |
| Terms of use | <https://www.gdeltproject.org/about.html#termsofuse>, reviewed for [gdelt-events](gdelt-events.md) on 2026-12-18; the same terms cover every GDELT dataset |
| Storage permitted? | Yes. The articles themselves belong to their outlets: only the headline and the link are kept, never the text |
| Redistribution / display permitted? | Yes: "You may redistribute, rehost, republish, and mirror any of the GDELT datasets in any form" |
| Attribution required | A citation of the GDELT Project with a link. WorldNexus shows "News headlines via the GDELT Project (https://www.gdeltproject.org/)" and names the outlet of each headline |
| Authentication | None |
| Environment variables | `PROVIDER_GDELT_ARTICLES_ENABLED`, `_MAX_FILES_PER_RUN` (1–96, default 4), `_RETENTION_DAYS` (1–365, default 30), `_POLL_INTERVAL_SECONDS`, `_TIMEOUT_SECONDS`, `_MAX_RETRIES`, `_RATE_LIMITS` |
| Access model | `open` |
| Rate limits | None published for the files. WorldNexus budget: 10 requests a minute, 500 a day (a normal run is 2 requests) |
| Polling interval | 15 minutes, as often as GDELT publishes. One file of 3 to 6 MB, about 400 MB a day |
| Raw payload retention | None. Headlines are deleted after 30 days |
| Source type (ADR-0027) | `aggregator`: GDELT lists other outlets' articles |
| Reviewed by / date | WorldNexus maintainers (Claude, for the project owner), 2026-12-23 |

## Mapping

- Each run reads `lastupdate.txt`, downloads the newest file (checking its size and
  MD5) and, after a gap, the missed ones up to `MAX_FILES_PER_RUN`.
- From each row: `<PAGE_TITLE>` → headline, `V2SOURCECOMMONNAME` → outlet,
  `V2DOCUMENTIDENTIFIER` → link, `V1THEMES` and the headline → topics
  ([ADR-0043](../decisions/0043-news-headlines-and-domain-pages.md)),
  `V1LOCATIONS` → countries, the file's time → `seen_at`,
  `<PAGE_PRECISEPUBTIMESTAMP>` → `published_at`.
- Kept: open-web articles with a headline that belong to at least one topic, in
  practice about a tenth of a file. Left out: paid notices, and pages published more
  than seven days before GDELT read them.
- Countries come from the place *names*. GDELT's country codes are FIPS 10-4,
  which collide with ISO (`AU` is Austria in one and Australia in the other).

## Notes

- **A headline is what an outlet wrote.** WorldNexus does not check it, and the
  pages say so.
- GDELT reads far more US and English-language outlets than others, so the
  counts measure coverage, not how much happened.
- A country is "mentioned", which is not the same as being the subject.
- GDELT decides which pages are news. Some are press releases or local notices.
- `published_at` is what the page's own markup claims. It is dropped when it lies
  after the time GDELT read the page.
