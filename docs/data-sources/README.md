# Data sources

Every external source must be documented here **before** its connector is
merged ([ADR-0010](../decisions/0010-data-provenance.md)). Create one file per
source, `<source-slug>.md`, using the template below.

Integrated sources (all disabled until `PROVIDER_<SLUG>_ENABLED=true`):

| Source | Slug | Review | Feeds |
|---|---|---|---|
| GDELT 2.0 Event Database | `gdelt-events` | [gdelt-events.md](gdelt-events.md) | protest, conflict and sanctions events coded from news |
| USGS real-time earthquake feeds | `usgs-earthquakes` | [usgs-earthquakes.md](usgs-earthquakes.md) | earthquakes |
| Open-Meteo forecast API | `open-meteo` | [open-meteo.md](open-meteo.md) | heavy precipitation and hail-storm forecasts for configured places |
| CISA Known Exploited Vulnerabilities | `cisa-kev` | [cisa-kev.md](cisa-kev.md) | vulnerabilities known to be exploited |
| GDACS disaster alerts | `gdacs-alerts` | [gdacs-alerts.md](gdacs-alerts.md) | cyclones, floods, droughts, forest fires, volcanoes, tsunamis |
| US National Weather Service alerts | `nws-alerts` | [nws-alerts.md](nws-alerts.md) | extreme weather warnings and watches in the United States |
| NVD critical vulnerabilities | `nvd-cves` | [nvd-cves.md](nvd-cves.md) | newly published vulnerabilities rated critical |
| GDELT news headlines (Global Knowledge Graph) | `gdelt-articles` | [gdelt-articles.md](gdelt-articles.md) | headlines on the domain pages (not events, [ADR-0044](../decisions/0044-news-headlines-and-domain-pages.md)) |
| NOAA aurora forecast | `noaa-aurora` | [noaa-aurora.md](noaa-aurora.md) | live layer on the globe, no events |
| NASA space station trajectory | `nasa-iss` | [nasa-iss.md](nasa-iss.md) | live layer on the globe, no events |
| Open-Meteo current weather | `open-meteo-current` | [open-meteo-current.md](open-meteo-current.md) | live layer on the globe, no events |

Reference data (no connector, read offline):

| Source | Review | Used for |
|---|---|---|
| ISO 3166-1 via Debian iso-codes / `pycountry` | [iso-3166.md](iso-3166.md) | `geo_country` rows and country normalization in enrichment ([ADR-0021](../decisions/0021-enrichment-and-deduplication.md)) |
| NASA Blue Marble and Earth at night | [nasa-earth-imagery.md](nasa-earth-imagery.md) | Surface of the 3D globe ([ADR-0029](../decisions/0029-globe-rendering-and-events-read-api.md)) |
| Natural Earth countries (via `world-atlas`) and populated places | [natural-earth.md](natural-earth.md) | Coasts, borders and names on the 3D globe ([ADR-0029](../decisions/0029-globe-rendering-and-events-read-api.md)) |

Connectors are built on the provider framework
([ADR-0019](../decisions/0019-provider-framework.md)) and run by the ingestion
pipeline ([ADR-0020](../decisions/0020-ingestion-pipeline.md)); how to add a
provider is in [docs/providers.md](../providers.md). A provider's
`metadata.review_doc` points at its file here.

## Template

```markdown
# <Source name>

| Field | Value |
|---|---|
| Owner / publisher | |
| Homepage | |
| Endpoint(s) used | |
| Domain / module | events / news / weather / markets / cyber / geo |
| License | (exact license name and link) |
| Terms of use | (link; date reviewed) |
| Storage permitted? | yes / no / conditions |
| Redistribution / display permitted? | yes / no / conditions |
| Attribution required | (exact wording if specified) |
| Authentication | none / API key (env var name only, never the key) |
| Environment variables | `PROVIDER_<SLUG>_*` names this provider reads |
| Access model | open / free_with_key / freemium / paid (never assume free and unlimited) |
| Rate limits | (every published limit: per second/minute/day, monthly quota, free vs paid tier) |
| Polling interval | |
| Raw payload retention | |
| Source type (ADR-0027) | primary, official, news, aggregator or unknown, and why |
| Reviewed by / date | |

## Notes
Data quality caveats, known gaps, location precision, update latency.
```
