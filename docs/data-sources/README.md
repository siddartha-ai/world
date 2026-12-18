# Data sources

Every external source must be documented here **before** its connector is
merged ([ADR-0010](../decisions/0010-data-provenance.md)). Create one file per
source, `<source-slug>.md`, using the template below.

**No sources are integrated yet.** The provider framework that connectors are
built on exists ([ADR-0019](../decisions/0019-provider-framework.md)); how to
add a provider is in [docs/providers.md](../providers.md). A provider's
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
| Reviewed by / date | |

## Notes
Data quality caveats, known gaps, location precision, update latency.
```
