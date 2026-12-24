import createClient from "openapi-fetch";
import type { components, paths } from "./schema";

/*
 * The typed API client. Types come from the backend's OpenAPI document
 * (`make api-client` regenerates schema.d.ts); never write API types by hand.
 *
 * Requests go to the same origin under /api/v1. In development Vite proxies
 * /api to the backend (vite.config.ts), so the browser never needs CORS.
 */

export type Schemas = components["schemas"];

export const api = createClient<paths>({
  // Absolute, because Request objects need one outside the browser (tests).
  baseUrl: typeof window === "undefined" ? "" : window.location.origin,
  // Looked up per call so tests can stub the global fetch.
  fetch: (request) => globalThis.fetch(request),
});

/** An API failure with what the user may quote when reporting it. */
export class ApiError extends Error {
  readonly status: number;
  readonly code: string | undefined;
  readonly requestId: string | undefined;
  /** Seconds the API asked to wait before trying again (429 and 503). */
  readonly retryAfter: number | undefined;

  constructor(
    message: string,
    status: number,
    code?: string,
    requestId?: string,
    retryAfter?: number,
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.requestId = requestId;
    this.retryAfter = retryAfter;
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function stringField(value: Record<string, unknown>, key: string): string | undefined {
  const field = value[key];
  return typeof field === "string" ? field : undefined;
}

/** The Retry-After header in seconds; its date form is not used by this API. */
function retryAfterSeconds(response: Response): number | undefined {
  const header = response.headers.get("retry-after");
  return header !== null && /^\d+$/.test(header) ? Number(header) : undefined;
}

interface FetchResult<T> {
  data?: { data: T } | undefined;
  error?: unknown;
  response: Response;
}

/**
 * Unwraps the `{data, meta}` envelope, or throws an ApiError built from the
 * Problem Details body (ADR-0016). Network failures surface as a rejected
 * promise from fetch itself and are mapped by `toApiError`.
 */
export async function unwrap<T>(request: Promise<FetchResult<T>>): Promise<T> {
  let result: FetchResult<T>;
  try {
    result = await request;
  } catch (cause) {
    if (cause instanceof DOMException && cause.name === "AbortError") throw cause;
    throw new ApiError("The WorldNexus API could not be reached.", 0);
  }
  const { data, error, response } = result;
  if (data !== undefined && response.ok) return data.data;
  const problem = isRecord(error) ? error : {};
  const message =
    stringField(problem, "detail") ??
    stringField(problem, "title") ??
    `The API answered ${String(response.status)}.`;
  throw new ApiError(
    message,
    response.status,
    stringField(problem, "code"),
    stringField(problem, "request_id") ?? response.headers.get("x-request-id") ?? undefined,
    retryAfterSeconds(response),
  );
}
