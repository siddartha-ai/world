import {
  ApiConnectionError,
  ApiError,
  ConfigurationError,
  RateLimitError,
  errorForStatus,
} from "./errors.js";
import type {
  Country,
  Earthquake,
  Event,
  EventDetail,
  Liveness,
  Page,
  ProblemDetails,
  Provider,
  Readiness,
  SeverityLevel,
  Source,
  Status,
  WeatherEvent,
} from "./types.js";
import { VERSION } from "./version.js";

const API_PREFIX = "/api/v1";
const DEFAULT_API_URL = "http://localhost:8000";
const RETRY_STATUSES = new Set([429, 502, 503, 504]);
const MAX_PAGE_SIZE = 200;
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export type FetchLike = (input: string, init: RequestInit) => Promise<Response>;

export interface ClientOptions {
  /** Base URL of the instance. Default `http://localhost:8000`. */
  apiUrl?: string;
  /** Optional API key, sent as `X-API-Key` (higher rate limit). */
  apiKey?: string;
  /** Milliseconds per request. Default 15000. */
  timeoutMs?: number;
  /** Retries after 429/502/503/504, timeouts and network failures. Default 2. */
  maxRetries?: number;
  /** Longest wait between retries in milliseconds, also caps `Retry-After`. Default 30000. */
  maxRetryWaitMs?: number;
  /** A `fetch` implementation. Default the global `fetch` (Node 20+, browsers). */
  fetch?: FetchLike;
  /** For tests: how to wait between retries. */
  sleep?: (ms: number) => Promise<void>;
}

/** `minLon, minLat, maxLon, maxLat` in WGS 84. */
export type BBox = readonly [number, number, number, number];
export type Sort = "newest" | "oldest";

export interface PageOptions {
  limit?: number;
  cursor?: string;
  sort?: Sort;
}

export interface TimeFilter {
  /** Occurred at or after. A `Date` or an ISO 8601 string with an offset. */
  since?: Date | string;
  /** Occurred before. */
  until?: Date | string;
  bbox?: BBox;
}

export interface EventSearch extends PageOptions, TimeFilter {
  query?: string;
  categories?: string[];
  countries?: string[];
  severities?: SeverityLevel[];
  sources?: string[];
}

export interface EarthquakeQuery extends PageOptions, TimeFilter {
  minMagnitude?: number;
  countries?: string[];
}

export interface WeatherQuery extends PageOptions, TimeFilter {
  /** Place name to match. */
  place?: string;
  countries?: string[];
}

export interface IterateOptions {
  /** Stop after this many items. */
  maxItems?: number;
  /** Items per request. Default 100. */
  pageSize?: number;
}

type Query = Record<string, string | number | string[] | undefined>;

interface Envelope<T> {
  data: T;
  requestId: string | null;
}

interface PageDocument<T> {
  items?: T[];
  page?: { next_cursor?: string | null; limit?: number };
  sources?: Source[];
}

export function normalizeApiUrl(value: string): string {
  let parsed: URL;
  try {
    parsed = new URL(value.trim());
  } catch {
    throw new ConfigurationError(`API URL must be an http(s) URL, got ${JSON.stringify(value)}`);
  }
  if (parsed.protocol !== "http:" && parsed.protocol !== "https:") {
    throw new ConfigurationError(`API URL must be an http(s) URL, got ${JSON.stringify(value)}`);
  }
  if (parsed.username || parsed.password) {
    throw new ConfigurationError("API URL must not contain credentials; pass apiKey instead");
  }
  if (parsed.search || parsed.hash) {
    throw new ConfigurationError("API URL must not have a query or fragment");
  }
  let path = parsed.pathname.replace(/\/+$/, "");
  if (path.endsWith(API_PREFIX)) path = path.slice(0, -API_PREFIX.length);
  return `${parsed.origin}${path}`;
}

function iso(value: Date | string | undefined, name: string): string | undefined {
  if (value === undefined) return undefined;
  if (value instanceof Date) {
    if (Number.isNaN(value.getTime())) throw new TypeError(`${name} is an invalid Date`);
    return value.toISOString();
  }
  if (!/([zZ]|[+-]\d{2}:?\d{2})$/.test(value) || Number.isNaN(Date.parse(value))) {
    throw new TypeError(`${name} must be ISO 8601 with an offset (Z or +00:00)`);
  }
  return value;
}

function limit(value: number | undefined): number | undefined {
  if (value === undefined) return undefined;
  if (!Number.isInteger(value) || value < 1 || value > MAX_PAGE_SIZE) {
    throw new RangeError(`limit must be an integer between 1 and ${MAX_PAGE_SIZE}`);
  }
  return value;
}

function upper(values: string[] | undefined): string[] | undefined {
  return values?.length ? values.map((v) => v.toUpperCase()) : undefined;
}

function list<T>(values: T[] | undefined): T[] | undefined {
  return values?.length ? values : undefined;
}

function common(options: PageOptions & TimeFilter): Query {
  return {
    start: iso(options.since, "since"),
    end: iso(options.until, "until"),
    bbox: options.bbox?.join(","),
    sort: options.sort,
    limit: limit(options.limit),
    cursor: options.cursor,
  };
}

function eventId(value: string): string {
  if (!UUID.test(value))
    throw new TypeError(`event id must be a UUID, got ${JSON.stringify(value)}`);
  return value.toLowerCase();
}

function retryAfterMs(response: Response): number | null {
  const header = response.headers.get("Retry-After")?.trim();
  if (!header) return null;
  if (/^\d+$/.test(header)) return Number(header) * 1000;
  const at = Date.parse(header);
  return Number.isNaN(at) ? null : Math.max(0, at - Date.now());
}

async function readJson(response: Response): Promise<unknown> {
  const text = await response.text();
  try {
    return JSON.parse(text) as unknown;
  } catch {
    return undefined;
  }
}

class Http {
  readonly apiUrl: string;
  readonly hasApiKey: boolean;
  private readonly headers: Record<string, string>;
  private readonly timeoutMs: number;
  private readonly maxRetries: number;
  private readonly maxRetryWaitMs: number;
  private readonly fetchImpl: FetchLike;
  private readonly sleep: (ms: number) => Promise<void>;

  constructor(options: ClientOptions) {
    this.apiUrl = normalizeApiUrl(options.apiUrl ?? DEFAULT_API_URL);
    this.timeoutMs = options.timeoutMs ?? 15_000;
    this.maxRetries = options.maxRetries ?? 2;
    this.maxRetryWaitMs = options.maxRetryWaitMs ?? 30_000;
    if (!(this.timeoutMs > 0)) throw new ConfigurationError("timeoutMs must be positive");
    if (!Number.isInteger(this.maxRetries) || this.maxRetries < 0) {
      throw new ConfigurationError("maxRetries must be a non-negative integer");
    }
    const fetchImpl = options.fetch ?? globalThis.fetch?.bind(globalThis);
    if (!fetchImpl) throw new ConfigurationError("no fetch available; pass options.fetch");
    this.fetchImpl = fetchImpl;
    this.sleep = options.sleep ?? ((ms) => new Promise((resolve) => setTimeout(resolve, ms)));
    this.headers = { Accept: "application/json" };
    // Outside browsers, identify the SDK. In browsers a User-Agent header would only
    // trigger a CORS preflight the API does not allow.
    if (typeof document === "undefined") {
      this.headers["User-Agent"] = `worldnexus-sdk-typescript/${VERSION}`;
    }
    const key = options.apiKey?.trim();
    if (key) this.headers["X-API-Key"] = key;
    this.hasApiKey = Boolean(key);
  }

  url(path: string, query: Query = {}): string {
    const params = new URLSearchParams();
    for (const [name, value] of Object.entries(query)) {
      if (value === undefined) continue;
      for (const item of Array.isArray(value) ? value : [value]) params.append(name, String(item));
    }
    const search = params.toString();
    return `${this.apiUrl}${API_PREFIX}${path}${search ? `?${search}` : ""}`;
  }

  async get<T>(path: string, query?: Query): Promise<Envelope<T>> {
    const url = this.url(path, query);
    for (let attempt = 0; ; attempt++) {
      let failure: WorldNexusFailure;
      let waitMs: number | null = null;
      let response: Response | undefined;
      try {
        response = await this.fetchImpl(url, {
          method: "GET",
          headers: this.headers,
          redirect: "manual",
          signal: AbortSignal.timeout(this.timeoutMs),
        });
      } catch (error) {
        const timedOut = error instanceof DOMException && error.name === "TimeoutError";
        failure = new ApiConnectionError(
          timedOut
            ? `WorldNexus at ${this.apiUrl} timed out`
            : `Could not reach WorldNexus at ${this.apiUrl}`,
          { cause: error },
        );
      }
      if (response) {
        if (response.status >= 200 && response.status < 300) return this.parse<T>(response);
        if (response.status === 0 || (response.status >= 300 && response.status < 400)) {
          throw new ApiConnectionError("WorldNexus answered with a redirect; check the API URL");
        }
        const retryable = RETRY_STATUSES.has(response.status);
        if (!retryable || attempt >= this.maxRetries) throw await this.error(response);
        await response.body?.cancel();
        failure = new ApiError(response.status);
        waitMs = retryAfterMs(response);
      }
      if (attempt >= this.maxRetries) throw failure!;
      await this.sleep(this.backoff(attempt, waitMs));
    }
  }

  private backoff(attempt: number, retryAfter: number | null): number {
    if (retryAfter !== null) return Math.min(retryAfter, this.maxRetryWaitMs);
    const base = Math.min(500 * 2 ** attempt, this.maxRetryWaitMs);
    return base * (0.5 + Math.random() / 2);
  }

  private async parse<T>(response: Response): Promise<Envelope<T>> {
    const document = await readJson(response);
    if (typeof document !== "object" || document === null || !("data" in document)) {
      throw new ApiConnectionError(
        "The API returned something that is not a WorldNexus document; check the API URL",
      );
    }
    const meta = (document as { meta?: { request_id?: unknown } }).meta;
    const requestId = typeof meta?.request_id === "string" ? meta.request_id : null;
    return { data: (document as { data: T }).data, requestId };
  }

  private async error(response: Response): Promise<ApiError> {
    const body = await readJson(response);
    const problem =
      typeof body === "object" && body !== null ? (body as Partial<ProblemDetails>) : {};
    const ErrorClass = errorForStatus(response.status);
    const error = new ErrorClass(response.status, problem, response.headers.get("X-Request-ID"));
    if (error instanceof RateLimitError) {
      const wait = retryAfterMs(response);
      error.retryAfter = wait === null ? null : wait / 1000;
    }
    return error;
  }
}

type WorldNexusFailure = ApiConnectionError | ApiError;

function toPage<T>(envelope: Envelope<PageDocument<T>>, requested?: number): Page<T> {
  const data = envelope.data ?? {};
  return {
    items: data.items ?? [],
    nextCursor: data.page?.next_cursor ?? null,
    limit: data.page?.limit ?? requested ?? 0,
    sources: data.sources ?? [],
    requestId: envelope.requestId,
  };
}

async function* iterate<T>(
  fetchPage: (cursor: string | undefined) => Promise<Page<T>>,
  maxItems?: number,
): AsyncGenerator<T, void, undefined> {
  if (maxItems !== undefined && maxItems < 0) throw new RangeError("maxItems must not be negative");
  let cursor: string | undefined;
  let yielded = 0;
  for (;;) {
    const page = await fetchPage(cursor);
    for (const item of page.items) {
      if (maxItems !== undefined && yielded >= maxItems) return;
      yield item;
      yielded++;
    }
    if (!page.nextCursor || page.items.length === 0) return;
    cursor = page.nextCursor;
  }
}

class Events {
  constructor(private readonly http: Http) {}

  /** One page of events (`GET /events`). Filters combine; values in one filter are alternatives. */
  async search(options: EventSearch = {}): Promise<Page<Event>> {
    const envelope = await this.http.get<PageDocument<Event>>("/events", {
      ...common(options),
      q: options.query,
      category: list(options.categories),
      country: upper(options.countries),
      severity: list(options.severities),
      source: list(options.sources),
    });
    return toPage(envelope, options.limit);
  }

  /** Every matching event, following cursors (`for await (const e of client.events.iterate(...))`). */
  iterate(
    options: Omit<EventSearch, "cursor" | "limit"> & IterateOptions = {},
  ): AsyncGenerator<Event, void, undefined> {
    const { maxItems, pageSize = 100, ...filters } = options;
    return iterate((cursor) => this.search({ ...filters, cursor, limit: pageSize }), maxItems);
  }

  /** One event with locations, evidence and source records (`GET /events/{id}`). */
  async get(id: string): Promise<EventDetail> {
    return (await this.http.get<EventDetail>(`/events/${eventId(id)}`)).data;
  }
}

class Earthquakes {
  constructor(private readonly http: Http) {}

  /** One page of earthquakes with magnitude, depth and alerts (`GET /earthquakes`). */
  async list(options: EarthquakeQuery = {}): Promise<Page<Earthquake>> {
    const envelope = await this.http.get<PageDocument<Earthquake>>("/earthquakes", {
      ...common(options),
      min_magnitude: options.minMagnitude,
      country: upper(options.countries),
    });
    return toPage(envelope, options.limit);
  }

  iterate(
    options: Omit<EarthquakeQuery, "cursor" | "limit"> & IterateOptions = {},
  ): AsyncGenerator<Earthquake, void, undefined> {
    const { maxItems, pageSize = 100, ...filters } = options;
    return iterate((cursor) => this.list({ ...filters, cursor, limit: pageSize }), maxItems);
  }
}

class Weather {
  constructor(private readonly http: Http) {}

  /** One page of severe-weather events (`GET /weather`). `weather.forecast` items are model forecasts, not warnings. */
  async list(options: WeatherQuery = {}): Promise<Page<WeatherEvent>> {
    const envelope = await this.http.get<PageDocument<WeatherEvent>>("/weather", {
      ...common(options),
      q: options.place,
      country: upper(options.countries),
    });
    return toPage(envelope, options.limit);
  }

  iterate(
    options: Omit<WeatherQuery, "cursor" | "limit"> & IterateOptions = {},
  ): AsyncGenerator<WeatherEvent, void, undefined> {
    const { maxItems, pageSize = 100, ...filters } = options;
    return iterate((cursor) => this.list({ ...filters, cursor, limit: pageSize }), maxItems);
  }
}

class Countries {
  constructor(private readonly http: Http) {}

  /** Every ISO 3166-1 country (`GET /countries`). */
  async list(): Promise<Country[]> {
    return (await this.http.get<Country[]>("/countries")).data;
  }

  /** One country by alpha-2 or alpha-3 code (`GET /countries/{code}`). */
  async get(code: string): Promise<Country> {
    if (!/^[A-Za-z]{2,3}$/.test(code)) {
      throw new TypeError(
        `country code must be ISO 3166-1 alpha-2 or alpha-3, got ${JSON.stringify(code)}`,
      );
    }
    return (await this.http.get<Country>(`/countries/${code.toUpperCase()}`)).data;
  }
}

class Sources {
  constructor(private readonly http: Http) {}

  /** Data sources with license, attribution and health (`GET /providers`). */
  async list(): Promise<Provider[]> {
    return (await this.http.get<Provider[]>("/providers")).data;
  }
}

/**
 * A client for one WorldNexus instance's public API (`GET` only).
 *
 * Retries 429, 502, 503, 504, timeouts and network failures `maxRetries` times
 * with exponential backoff and `Retry-After`. Errors are `WorldNexusError`s.
 */
export class WorldNexus {
  readonly events: Events;
  readonly earthquakes: Earthquakes;
  readonly weather: Weather;
  readonly countries: Countries;
  readonly sources: Sources;
  private readonly http: Http;

  constructor(options: ClientOptions = {}) {
    this.http = new Http(options);
    this.events = new Events(this.http);
    this.earthquakes = new Earthquakes(this.http);
    this.weather = new Weather(this.http);
    this.countries = new Countries(this.http);
    this.sources = new Sources(this.http);
  }

  get apiUrl(): string {
    return this.http.apiUrl;
  }

  /** Whether requests carry an API key (the key itself is never exposed). */
  get hasApiKey(): boolean {
    return this.http.hasApiKey;
  }

  /** Liveness, readiness and data sources of the instance. */
  async status(): Promise<Status> {
    const [liveness, readiness, providers] = await Promise.all([
      this.http.get<Liveness>("/health"),
      this.http.get<Readiness>("/health/ready"),
      this.sources.list(),
    ]);
    return { apiUrl: this.apiUrl, liveness: liveness.data, readiness: readiness.data, providers };
  }
}
