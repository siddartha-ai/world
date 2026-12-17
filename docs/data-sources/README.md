# Data sources

Every external source must be documented here **before** its connector is
merged ([ADR-0010](../decisions/0010-data-provenance.md)). Create one file per
source, `<source-slug>.md`, using the template below.

**No sources are integrated yet.**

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
| Rate limits | |
| Polling interval | |
| Raw payload retention | |
| Reviewed by / date | |

## Notes
Data quality caveats, known gaps, location precision, update latency.
```
