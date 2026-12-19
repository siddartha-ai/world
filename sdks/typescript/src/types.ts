/**
 * Response types, all generated from the public API's OpenAPI document
 * (src/schema.ts, `pnpm generate:api`). None is written by hand.
 */
import type { components } from "./schema.js";

type Schemas = components["schemas"];

export type Event = Schemas["EventSummary"];
export type EventDetail = Schemas["EventDetail"];
export type Earthquake = Schemas["Earthquake"];
export type WeatherEvent = Schemas["WeatherEvent"];
export type Country = Schemas["CountryOut"];
export type Source = Schemas["SourceOut"];
export type Provider = Schemas["ProviderStatus"];
export type Liveness = Schemas["Liveness"];
export type Readiness = Schemas["Readiness"];
export type ProblemDetails = Schemas["ProblemDetails"];
export type SeverityLevel = Schemas["SeverityLevel"];

/** One page of results. Pass `nextCursor` back as `cursor` for the next page. */
export interface Page<T> {
  items: T[];
  nextCursor: string | null;
  limit: number;
  /** Sources of the items: credit them when you show the data. */
  sources: Source[];
  requestId: string | null;
}

/** What `WorldNexus.status()` returns. */
export interface Status {
  apiUrl: string;
  liveness: Liveness;
  readiness: Readiness;
  providers: Provider[];
}
