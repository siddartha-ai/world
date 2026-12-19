# worldnexus-sdk (TypeScript)

Typed client for the [WorldNexus](https://github.com/siddartha-ai/world) public
REST API, for Node 20+ and browsers. ESM, no runtime dependencies. Version
0.1.0, [semantic versioning](https://semver.org/), Apache-2.0.

It reuses the public API (`GET` requests to `/api/v1`); every response type is
generated from the API's OpenAPI document. Quick start:
[docs/api/sdks.md](../../docs/api/sdks.md). Design:
[ADR-0036](../../docs/decisions/0036-cli-and-sdks.md).

## Install

Not published yet. From a checkout: `pnpm build` here, then
`pnpm add /path/to/world/sdks/typescript` in your project.

## Use

```ts
import { NotFoundError, WorldNexus } from "worldnexus-sdk";

const client = new WorldNexus({
  apiUrl: "http://localhost:8000",
  apiKey: process.env.WORLDNEXUS_API_KEY, // optional
});

const page = await client.events.search({
  query: "flood",
  countries: ["IN"],
  since: new Date(Date.now() - 7 * 86_400_000),
  limit: 20,
});
for (const event of page.items) console.log(event.occurred_at, event.severity.level, event.title);

// Every page, following cursors:
for await (const quake of client.earthquakes.iterate({ minMagnitude: 5, maxItems: 500 })) {
  console.log(quake.earthquake.magnitude, quake.title);
}

try {
  await client.events.get("0190a4c2-0000-7000-8000-000000000000");
} catch (error) {
  if (error instanceof NotFoundError) console.log(error.status, error.code, error.requestId);
}
```

| Method                                                                                                                                                        | API                                          |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------- |
| `events.search({ query, categories, countries, severities, sources, since, until, bbox, sort, limit, cursor })` / `events.iterate({... maxItems, pageSize })` | `GET /events`                                |
| `events.get(id)`                                                                                                                                              | `GET /events/{id}`                           |
| `earthquakes.list({ minMagnitude, countries, since, until, bbox, ... })` / `.iterate(...)`                                                                    | `GET /earthquakes`                           |
| `weather.list({ place, countries, since, until, ... })` / `.iterate(...)`                                                                                     | `GET /weather`                               |
| `countries.list()` / `countries.get(code)`                                                                                                                    | `GET /countries`, `GET /countries/{code}`    |
| `sources.list()`                                                                                                                                              | `GET /providers`                             |
| `status()`                                                                                                                                                    | `GET /health`, `/health/ready`, `/providers` |

- **Options:** `apiUrl` (default `http://localhost:8000`), `apiKey`,
  `timeoutMs` (15000), `maxRetries` (2), `maxRetryWaitMs` (30000), `fetch`
  (a custom implementation).
- **Pagination:** pages have `items`, `nextCursor`, `limit`, `sources` and
  `requestId`. Feed endpoints (earthquakes, weather) list the page's
  `sources`; on events, each item carries its `source`.
- **Retries:** 429, 502, 503, 504, timeouts and network failures, with
  exponential backoff and jitter, honouring `Retry-After`.
- **Errors:** all extend `WorldNexusError`: `ApiError` (`status`, `code`,
  `detail`, `requestId`, `errors`) with `AuthenticationError`, `NotFoundError`,
  `ValidationError`, `RateLimitError` (`retryAfter` seconds), `ServerError`;
  `ApiConnectionError`; `ConfigurationError`. Bad arguments throw `TypeError`
  or `RangeError` before any request.
- **Types:** `Event`, `EventDetail`, `Earthquake`, `WeatherEvent`, `Country`,
  `Source`, `Provider`, `Page<T>`, `Status`, plus the generated `components`
  and `paths`.
- **Browsers:** the API must allow your origin (`CORS_ALLOW_ORIGINS`). Do not
  ship an API key in a public web page.
- **Data:** WorldNexus returns only what it stored; credit the sources when you
  show the data, and treat text fields as untrusted (never inject them as HTML).

## Development

```bash
pnpm install
pnpm test && pnpm typecheck && pnpm format:check
pnpm generate:api   # after `make api-client` updated ../openapi.json
pnpm build          # dist/ (prepublishOnly runs all checks first)
```

Examples: [examples/](examples/).
