# ADR-0044: News headlines and the seven domain pages

- **Status:** Accepted
- **Date:** 2026-12-23
- **Deciders:** WorldNexus maintainers (requested by the project owner)

## Context

Seven sections of the web app (Geopolitics, Finance, Cyber Intelligence, Climate
& Disasters, Maritime & Trade, Infrastructure, Technology) were placeholders
marked "Soon". The project owner asked for all of them to be completed. They
belong to roadmap phases 3 to 6, so this pulls a first version of each forward.

The stored events could fill only two of them: GDELT events are nearly all
`geopolitics`, and earthquakes and weather are `natural-disaster` and `weather`.
Nothing stored is about finance, shipping, power grids or technology, and
WorldNexus never invents data ([ADR-0010](0010-data-provenance.md)).

What was needed was a source that covers all seven subjects, needs no key and
allows storage and display. GDELT's Global Knowledge Graph (GKG) lists every
article GDELT read, with its headline, outlet, link, themes and places, under the
terms already reviewed for the event data.

## Decision

1. **A `news` module with one table, `news_article`** (migration `0015`). It
   stores a headline, its outlet, its link, when GDELT read it, the countries
   mentioned and the topics. **No article text, no people, no raw record.**
   Articles are deleted after 30 days (`PROVIDER_GDELT_ARTICLES_RETENTION_DAYS`).
2. **Headlines are not events.** An article has no place and time of an
   occurrence, so turning one into an event would mean guessing both. Articles
   never appear on the globe, in event counts or as evidence. News runs record no
   polling window, so they do not count as event coverage
   ([ADR-0033](0033-historical-replay.md)): a run without any window is left out
   of the coverage, instead of making it "unknown".
3. **A transparent topic rule.** An article is listed under a topic only if a
   GDELT theme of that topic **and** a word in the headline both match. The two
   that matched are stored and returned by the API, and the page shows the word
   ("Listed for “ransomware”"). Themes alone file a football team called the
   Pirates under piracy; words alone file sports "storms" under weather. The rule
   favours precision: an article that is about a subject but does not say so in
   its headline is missed. English headlines only.
4. **A syndicated headline is listed once**, with the number of articles that
   carry it. Copies are matched on the headline without the site's name, case and
   punctuation.
5. **`GET /api/v1/headlines` and `/headlines/stats`** serve them, with filters for
   topic, country, words and time. `/api/v1/news` already exists and keeps its
   meaning: events reported by news sources ([ADR-0034](0034-public-rest-api.md)).
6. **`cisa-kev`, a fourth event provider.** Each entry of CISA's Known Exploited
   Vulnerabilities catalog becomes a `cybersecurity/vulnerability` event dated the
   day CISA listed it, without a location or severity, because the catalog gives
   neither. It is read from CISA's own GitHub mirror.
7. **Three more official sources, `gdacs-alerts`, `nws-alerts` and `nvd-cves`**, for
   the Climate & Disasters and Cyber Intelligence pages. Severity is taken over only
   where the source itself rates impact: GDACS's alert level and the weather
   service's CAP severity. A CVSS score rates a flaw, not an occurrence, so it is
   kept as the native value and the level stays "unknown"; otherwise some five
   "extreme" events a day would outrank wars and earthquakes in every
   severity-ordered list. For the same reason only `Extreme` weather alerts are read
   by default: `Severe` ones numbered about 300 on the day this was written.
   GDACS's earthquakes are not turned into events, because USGS has them already.
8. **One page component for the seven sections** (`features/domains`), driven by a
   configuration per topic: headlines, event feeds, countries mentioned, headlines
   over time and the state of the page's sources. Each page says what it does not
   have, such as market prices.

## Consequences

- Every section shows real data once `PROVIDER_GDELT_ARTICLES_ENABLED=true`, and
  says how to turn the source on until then.
- The rule is WorldNexus's own editorial choice. Its word lists
  (`modules/news/topics.py`) need care when changed and cover English only.
- With `gdelt-events` video links on as well, the same GKG file (3 to 6 MB) is
  downloaded twice every 15 minutes, once per provider. Providers stay independent;
  sharing a download is worth building only if the traffic becomes a problem.
- Nothing links an article to an event yet; that stays in roadmap phase 3.
- GDACS publishes XML, the first source to do so. It is parsed with the standard
  library, after refusing any document with a type declaration (the way entity
  expansion attacks start), so there is no new dependency.
- Market data, sanctions lists, ship positions and outage feeds stay in phases 4
  to 6, each needing a source whose terms allow it.

## Alternatives considered

- **Turning headlines into events:** gives every page a globe layer, but with
  guessed places and times. Rejected (ADR-0010).
- **The GDELT DOC 2.0 API:** the same headlines by keyword search, but rate limited
  per address and without GDELT's themes in the answer.
- **RSS feeds of publishers:** terms differ per publisher and many forbid
  redistribution; each would need its own review.
- **A language model as classifier:** better recall, but a cost for every article,
  and its reasons cannot be shown as plainly as a matched word.
- **NASA EONET for natural events:** examined and left out. Of its 35 events in 30
  days, 19 were planned burns and 12 were icebergs; the cyclone was already in GDACS.
- **Loosening the topic rule to themes only:** in the two files examined that lists
  about two thirds of all articles (473 of 704, 898 of 1,370) instead of about a
  tenth (68 and 164), with many that only touch a subject.
