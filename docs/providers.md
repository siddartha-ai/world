# Adding a data provider

This guide is for contributors who want WorldNexus to read from a new external
source. The framework behind it is described in
[ADR-0019](decisions/0019-provider-framework.md); the code lives in
`apps/api/src/worldnexus/modules/sources/providers/`.

A provider is one class with **metadata**, a **`fetch`** method and a
**`normalize`** method. The framework handles HTTP, credentials, timeouts,
retries, request budgets, logging, error reporting and health. You never edit
the framework, the registry or the ingestion engine to add one.

> **Registered providers:** `gdelt-events`, `usgs-earthquakes`, `open-meteo`,
> `cisa-kev`, `gdacs-alerts`, `nws-alerts` and `nvd-cves` ([data sources](data-sources/README.md)) feed canonical events through
> the ingestion pipeline ([ADR-0020](decisions/0020-ingestion-pipeline.md));
> `gdelt-articles` feeds headlines through the `news` module
> ([ADR-0044](decisions/0044-news-headlines-and-domain-pages.md)). Read
> their code in `apps/api/src/worldnexus/modules/events/connectors/` for real
> examples. `noaa-aurora`, `nasa-iss` and `open-meteo-current` feed the globe's
> live layers instead of events ([ADR-0043](decisions/0043-live-layers.md)). Every new provider needs the data-source review in step 1 before
> its code can merge (CLAUDE.md §2.7).

## Checklist

1. [Review the source](#1-review-the-source) in `docs/data-sources/<slug>.md`.
2. [Record real responses](#2-record-real-responses) as test fixtures.
3. [Write the provider class](#3-write-the-provider) in the module it feeds.
4. [Register it](#4-register-it) with one entry-point line.
5. [Document its configuration](#5-configuration) in `.env.example`.
6. [Test it](#6-test-it) against the recorded responses.
7. Open a pull request with the review, the code, the fixtures and the tests.

## 1. Review the source

Copy the template in [data-sources/README.md](data-sources/README.md) to
`docs/data-sources/<slug>.md` and fill in every row: license, terms (with the
date you read them), whether storage and display are allowed, the exact
attribution wording, authentication, **rate limits and quotas** and the
access model. Only sources whose terms allow our use are accepted.

Do not assume a source is free or unlimited. Look for: requests per second,
minute, hour or day; monthly quotas; whether a key is needed; what the free
tier allows; fair-use wording. If the provider publishes no limit, pick a
conservative budget (for example 1 request per 10 seconds) and say so in the
review.

The slug is lower case, `a-z 0-9 - _`, at most 64 characters, and names the
source and product, for example `usgs-earthquakes`.

## 2. Record real responses

Contract tests replay **real** responses; never handcraft "realistic" data
(ADR-0010). Fetch a few representative responses (normal, empty, and any
error shape the docs describe) and save them under
`apps/api/tests/fixtures/<slug>/`, each with a note beside it (a
`README.md` in that folder) giving the URL without credentials, the capture
date and the license. Strip anything personal or secret before committing.

## 3. Write the provider

Put it in the module whose data it produces:
`apps/api/src/worldnexus/modules/<module>/connectors/<source>.py`
(for event sources, `modules/events/connectors/`). Import framework names only
from `worldnexus.modules.sources`.

The example below is **illustrative**: `example.org` stands in for a real
host, and every value must come from your review.

```python
"""Example Agency alerts: a feed of public alerts (docs/data-sources/example-alerts.md)."""

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from worldnexus.modules.events import CanonicalEvent  # the domain format this module uses
from worldnexus.modules.sources import (
    AccessModel,
    AccessPolicy,
    Attribution,
    AuthKind,
    AuthSpec,
    BaseProvider,
    FetchWindow,
    NormalizationError,
    ProviderDomain,
    ProviderMetadata,
    RateWindow,
    RawRecord,
)

FEED_URL = "https://api.example.org/v2/alerts"


# The source's documented response format. Validation makes a format change
# at the source fail loudly instead of producing bad data.
class AlertsResponse(BaseModel):
    alerts: list[dict[str, object]] = Field(max_length=10_000)


class Alert(BaseModel):
    model_config = ConfigDict(extra="allow")  # keep fields we don't use

    id: str = Field(min_length=1, max_length=200)
    headline: str = Field(max_length=500)
    issued: AwareDatetime
    link: str | None = None


class ExampleAlertsProvider(BaseProvider[CanonicalEvent]):
    metadata = ProviderMetadata(
        slug="example-alerts",
        name="Example Agency alerts",
        description="Public alerts published by the Example Agency.",
        domain=ProviderDomain.EVENTS,
        publisher="Example Agency",
        homepage_url="https://example.org/",
        documentation_url="https://example.org/api/docs",
        terms_url="https://example.org/terms",
        attribution=Attribution(
            text="Contains data from the Example Agency",
            url="https://example.org/",
            license="CC BY 4.0",
            license_url="https://creativecommons.org/licenses/by/4.0/",
        ),
        access=AccessPolicy(
            model=AccessModel.FREE_WITH_KEY,
            # Every attempt, retries included, counts against these.
            rate_limits=(
                RateWindow(requests=30, period_seconds=60),
                RateWindow(requests=1_000, period_seconds=86_400),
            ),
            notes="Free key; 1,000 requests a day on the free plan.",
            pricing_url="https://example.org/pricing",
        ),
        auth=AuthSpec(kind=AuthKind.API_KEY_HEADER, name="X-Api-Key"),
        allowed_hosts=frozenset({"api.example.org"}),
        review_doc="docs/data-sources/example-alerts.md",
    )

    async def fetch(self, window: FetchWindow) -> list[RawRecord]:
        params = {"since": window.start.isoformat()} if window.start else {}
        response = await self.http.get_model(FEED_URL, AlertsResponse, params=params)
        records = []
        for raw in response.alerts:
            alert = self.validate(Alert, raw)
            records.append(
                RawRecord(
                    external_id=alert.id,
                    payload=raw,  # verbatim; stored as published
                    source_url=alert.link,
                    published_at=alert.issued,
                )
            )
        return records

    def normalize(self, record: RawRecord) -> CanonicalEvent:
        alert = Alert.model_validate(record.payload)
        if "area" not in record.payload:
            # Never guess: reject the record; it is quarantined with this reason.
            raise NormalizationError(self.slug, "alert has no area")
        return CanonicalEvent.model_validate({...})  # map fields; see canonical-events.md
```

What the framework gives you inside a provider:

| Use | For |
|---|---|
| `self.http.get_json(url, params=..., headers=...)` | GET and decode JSON |
| `self.http.get_model(url, Model, params=...)` | GET, decode and validate |
| `self.http.request(method, url, ...)` | anything else; returns status, headers, bytes |
| `self.validate(Model, data)` | validate decoded data; raises `InvalidResponseError` with issues |
| `self.covers_from(moment)` | say how far back the answer reached, when the source offers a rolling period or a capped number of files; after downtime the run then records only that part as polled |
| `self.config` | resolved configuration (`settings` holds your own extra fields) |
| `self.logger` | a logger named `worldnexus.providers.<slug>` |

Rules the framework enforces, so you don't have to:

- Only HTTPS URLs on `allowed_hosts` can be requested; redirects are checked
  at every hop.
- The credential is added from `PROVIDER_<SLUG>_API_KEY` as `auth` says. Do
  not read it yourself, put it in URLs by hand or log it.
- Each attempt has a timeout covering the whole response, and a size cap.
- Timeouts, connection errors, 408, 425, 429 and 5xx are retried with
  exponential backoff and full jitter; `Retry-After` is honoured; 401, 403
  and other 4xx fail at once.
- Every attempt takes a slot from the provider's budget, shared by all
  processes through Redis. When the budget is spent the client waits up to
  `PROVIDERS_RATE_LIMIT_MAX_WAIT_SECONDS`, then raises
  `ProviderRateLimitedError`.

What `collect(window)` (called by the ingestion engine, not by you) does:
checks the provider is enabled and configured, calls `fetch`, records health,
calls `normalize` for each record, and returns a `ProviderResult` with the raw
records, the normalized items and the rejected records with their issues.
Records with a repeated `external_id` in one response are rejected.

Errors you may raise, all from `worldnexus.modules.sources`:

| Error | When |
|---|---|
| `InvalidResponseError` | the response is not what the provider documents (fails the fetch) |
| `NormalizationError` | one record cannot be mapped without guessing (rejects that record) |

A Pydantic `ValidationError` from `normalize` also rejects just that record.

If some valid records describe nothing (a deleted item, a forecast day with no
hazard), declare the provider as `BaseProvider[CanonicalEvent | None]` and
return `None` for them. The raw record is still stored; no event is created,
and an event created earlier from that record is retracted. Never build an
event from data the source did not publish.

Use `self.now()` (not `datetime.now`) for the fetch time, so tests can fix the clock.

### Metadata for ingestion

Optional `ProviderMetadata` fields used by the pipelines:
`source_type` (`primary`, `official`, `news`, `aggregator` or the default
`unknown`, copied to `sources_source.source_type`; it decides how the
provider's records are labelled as evidence, never whether they are true, so
review it with the terms and record it in the source's doc, see
[ADR-0027](decisions/0027-evidence-and-source-verification.md)),
`kind` (`api`, `feed` or `dataset`, copied to `sources_source.kind`) and
`poll_interval_seconds` (how often Celery beat polls the provider once it is
enabled; `None` means manual ingestion only). Base the interval on how often
the source publishes and on its limits.

### Extra settings

If the provider needs more configuration (a region, a dataset id), subclass
`ProviderSettings` and point `settings_model` at it. Its fields are read from
`PROVIDER_<SLUG>_<FIELD>`:

```python
class ExampleAlertsSettings(ProviderSettings):
    region: str = "global"

class ExampleAlertsProvider(BaseProvider[CanonicalEvent]):
    settings_model = ExampleAlertsSettings
    ...
```

## 4. Register it

Add one line to `apps/api/pyproject.toml`; the name must equal the slug:

```toml
[project.entry-points."worldnexus.providers"]
example-alerts = "worldnexus.modules.events.connectors.example_alerts:ExampleAlertsProvider"
```

Then run `uv sync` (or rebuild the dev image) so the entry point is
installed. The provider appears in `GET /api/v1/providers`.

A provider maintained outside this repository ships as a
[plugin](plugins/README.md) instead: the same class, contributed through the
`worldnexus.plugins` entry point with a manifest and permissions, and loaded
only when an operator enables it ([contributor guide](plugins/contributor-guide.md#4-adding-a-data-provider)).

## 5. Configuration

Providers are **disabled until enabled**. Add your provider's variables to
`.env.example` with safe placeholders, and list them in its review doc:

| Variable | Meaning |
|---|---|
| `PROVIDER_<SLUG>_ENABLED` | `true` to allow fetching (default `false`) |
| `PROVIDER_<SLUG>_API_KEY` | the credential, if `auth` uses one; never commit a real one |
| `PROVIDER_<SLUG>_TIMEOUT_SECONDS` | overrides `PROVIDERS_DEFAULT_TIMEOUT_SECONDS` |
| `PROVIDER_<SLUG>_MAX_RETRIES` | overrides `PROVIDERS_DEFAULT_MAX_RETRIES` |
| `PROVIDER_<SLUG>_RATE_LIMITS` | overrides the documented budget, e.g. `60/60,10000/86400` |
| `PROVIDER_<SLUG>_POLL_INTERVAL_SECONDS` | overrides how often beat polls it (60 s to 7 days) |

`<SLUG>` is the slug upper-cased with `-` written as `_`: `example-alerts`
reads `PROVIDER_EXAMPLE_ALERTS_*`. Framework defaults (`PROVIDERS_*`) are in
`.env.example` and `worldnexus.core.settings.Settings`. Inside docker compose
the `api` service reads `.env`, so setting them there is enough.

## 6. Test it

Tests never call the real service. Replay the recorded responses with
`httpx2.MockTransport` and an in-memory budget and health store:

```python
import json
from pathlib import Path

import httpx2

from worldnexus.modules.sources import (
    FetchWindow, InMemoryHealthStore, InMemoryRateLimitBackend, RateLimiter, build_provider,
)

FIXTURES = Path(__file__).parents[2] / "fixtures" / "example-alerts"

async def test_parses_recorded_response(offline_settings, monkeypatch):
    monkeypatch.setenv("PROVIDER_EXAMPLE_ALERTS_ENABLED", "true")
    monkeypatch.setenv("PROVIDER_EXAMPLE_ALERTS_API_KEY", "placeholder")
    body = json.loads((FIXTURES / "alerts-2026-12-18.json").read_text())
    provider = build_provider(
        ExampleAlertsProvider,
        settings=offline_settings,
        limiter=RateLimiter(InMemoryRateLimitBackend()),
        health=InMemoryHealthStore(),
        transport=httpx2.MockTransport(lambda request: httpx2.Response(200, json=body)),
    )
    async with provider:
        result = await provider.collect(FetchWindow())
    assert result.rejected == []
```

Cover at least: a normal response, an empty one, a response that fails
validation, and records your `normalize` must reject. The framework's own
behaviour (retries, budgets, auth, health) is already tested in
`apps/api/tests/unit/providers/`, against mock providers in
`tests/fixtures/mock_providers.py`.

## Health and status

`GET /api/v1/providers` (and `/api/v1/providers/{slug}`) shows every
registered provider with its metadata, attribution, terms and documentation
links, access model, the budget in force, whether a credential is configured
(never the credential), configuration errors (variable names only) and health:

| Status | Meaning |
|---|---|
| `disabled` | `PROVIDER_<SLUG>_ENABLED` is not `true` |
| `not_configured` | a required credential is missing, or a variable is invalid |
| `unknown` | enabled, no fetch recorded yet |
| `healthy` | the last fetch succeeded |
| `degraded` | 1 or 2 fetches in a row failed |
| `down` | 3 or more fetches in a row failed |
| `rate_limited` | the provider answered 429 and its `Retry-After` has not passed |

Health comes from real fetches only; the endpoint never calls a provider, so
checking it spends no quota.

## Running a provider

Event providers (those in `modules/events/connectors/`) are run by the
ingestion pipeline ([ADR-0020](decisions/0020-ingestion-pipeline.md)):

- **Scheduled:** the `beat` compose service polls every enabled provider every
  `poll_interval_seconds`; the `worker` service runs each poll as its own
  `events.ingest_provider` task. Providers are never called from API requests.
- **By hand:** `make ingest SOURCE=<slug>` (or
  `python -m worldnexus.ingest run <slug>` inside the api container). `list`
  shows providers and whether they are enabled; `runs <slug>` shows recent runs
  with their statistics.
- **Live check:** `make test-live` runs one real request per provider and
  checks it parses; `make record-fixtures` also saves the responses as
  recorded fixtures, replayed by `tests/unit/connectors/test_recorded_contracts.py`.
