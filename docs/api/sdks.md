# Developer quick start: CLI, Python SDK, TypeScript SDK

Three ways to use a WorldNexus instance from your own tools. All of them call
the [public REST API](public-api.md) and nothing else. Design:
[ADR-0036](../decisions/0036-cli-and-sdks.md). For AI assistants, see the
[MCP server](mcp.md).

| Tool | Package | Where |
|---|---|---|
| `worldnexus` CLI | ships with the Python SDK | [sdks/python](../../sdks/python) |
| Python SDK | `worldnexus-sdk` (import `worldnexus_sdk`), Python 3.13+ | [sdks/python](../../sdks/python) |
| TypeScript SDK | `worldnexus-sdk` (npm), Node 20+ and browsers | [sdks/typescript](../../sdks/typescript) |

The packages are versioned with [semantic versioning](https://semver.org/)
(0.1.0 now) and are not on PyPI or npm yet; install them from a checkout.

## 1. Have an instance to talk to

Start WorldNexus locally (`make dev`, see [development.md](../development.md));
the API is at `http://localhost:8000`. Turn on a data source if you want data
(for example `PROVIDER_USGS_EARTHQUAKES_ENABLED=true` in `.env`, then
`make ingest SOURCE=usgs-earthquakes`). WorldNexus serves only what it stored,
so an empty result means nothing stored matches.

An API key is optional; without one the anonymous rate limit applies. To get a
higher limit and per-key usage, create one on the instance:

```bash
make apikey ARGS="create my-scripts"   # prints the key once
```

## 2. CLI in two minutes

```bash
pip install ./sdks/python              # or: uv tool install ./sdks/python
worldnexus status                      # health, readiness, data sources
worldnexus events search flood --country IN --since 7d
worldnexus events get <event-id>
worldnexus earthquakes --min-magnitude 5 --since 24h
worldnexus countries list
worldnexus sources
```

Point it at another instance and store the key (prompted, saved owner-only):

```bash
worldnexus config set api-url https://worldnexus.example.org
worldnexus config set api-key
worldnexus config show                 # effective settings and where each comes from
```

Or use `WORLDNEXUS_API_URL` and `WORLDNEXUS_API_KEY`. Add `--json` for
scripts: `worldnexus --json events search quake | jq '.items[].title'`. The
next page's cursor is printed on stderr (`--cursor ...`). Exit codes: 0 ok,
1 API error, 2 usage or configuration error, 3 API unreachable.

## 3. Python

```python
from datetime import UTC, datetime, timedelta

from worldnexus_sdk import RateLimitError, WorldNexus

with WorldNexus("http://localhost:8000", api_key=None) as client:
    page = client.events.search(
        "earthquake", countries=["JP"], since=datetime.now(UTC) - timedelta(days=1)
    )
    for event in page.items:
        print(event.title, event.severity.level, event.source.attribution if event.source else "")

    for quake in client.earthquakes.iter(min_magnitude=6, max_items=100):
        print(quake.earthquake.magnitude, quake.earthquake.depth_km)

    print(client.countries.get("JP").name, len(client.sources.list()))
```

Methods, errors and options: [sdks/python/README.md](../../sdks/python/README.md).
Examples: [sdks/python/examples](../../sdks/python/examples).

## 4. TypeScript

```ts
import { WorldNexus } from "worldnexus-sdk";

const client = new WorldNexus({ apiUrl: "http://localhost:8000" });
const page = await client.weather.list({ place: "Osaka", limit: 10 });
for (const item of page.items) {
  const kind = item.weather.forecast ? "forecast" : "observed";
  console.log(item.title, kind);
}
for await (const event of client.events.iterate({ countries: ["IN"], maxItems: 200 })) {
  console.log(event.id, event.title);
}
```

Methods, errors and options: [sdks/typescript/README.md](../../sdks/typescript/README.md).
Examples: [sdks/typescript/examples](../../sdks/typescript/examples).

## 5. Things every client should do

- **Credit sources.** Feed pages list `sources`; events carry `source` with
  `attribution` and `license`. Show the attribution text with the data.
- **Treat text as untrusted.** Titles and descriptions come from external
  feeds. Escape them in HTML (never inject them as markup) and in terminals.
- **Respect limits.** The SDKs retry 429 answers with `Retry-After`; for bulk
  work use a key and the iterators' `max_items`.
- **Label forecasts and hypotheses.** Weather items with `forecast: true` are
  model forecasts, not warnings.

## 6. Working on the SDKs

```bash
make test-sdk     # pytest (Python SDK + CLI) and vitest (TypeScript SDK)
make lint-sdk     # ruff, mypy --strict; prettier, tsc
make format-sdk
make api-client   # after an API change: refreshes sdks/openapi.json and the TypeScript types
```

Both SDKs are checked against `sdks/openapi.json`: the TypeScript types are
generated from it, the Python models are tested against it, and a backend test
fails when it is out of date.

**Releasing** (maintainers, only after `make test-sdk` and `make lint-sdk`
pass): bump the version (Python `pyproject.toml` and `__version__`;
TypeScript `package.json` and `src/version.ts`, which a test compares), then
`uv build && uv publish` in `sdks/python` and `pnpm publish` in
`sdks/typescript` (its `prepublishOnly` runs the checks and the build again).
Breaking changes bump the major version.
