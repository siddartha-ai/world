import type { ProblemDetails } from "./types.js";

/** Base class for every error this SDK throws. */
export class WorldNexusError extends Error {
  constructor(message: string, options?: { cause?: unknown }) {
    super(message, options);
    this.name = new.target.name;
  }
}

/** The client was given an unusable setting (for example a bad base URL). */
export class ConfigurationError extends WorldNexusError {}

/** The API could not be reached, timed out, or answered with something that is not its API. */
export class ApiConnectionError extends WorldNexusError {}

type ValidationEntry = NonNullable<ProblemDetails["errors"]>[number];

/** The API answered with an error status and (usually) RFC 9457 Problem Details. */
export class ApiError extends WorldNexusError {
  readonly status: number;
  readonly code: string | null;
  readonly title: string | null;
  readonly detail: string | null;
  readonly requestId: string | null;
  readonly errors: ValidationEntry[];

  constructor(status: number, problem: Partial<ProblemDetails> = {}, requestId?: string | null) {
    const rid = problem.request_id ?? requestId ?? null;
    const message = problem.detail ?? problem.title ?? `HTTP ${status}`;
    const code = problem.code ?? null;
    const suffix = code || rid ? ` (code ${code ?? "none"}, request ${rid ?? "none"})` : "";
    super(`${status}: ${message}${suffix}`);
    this.status = status;
    this.code = code;
    this.title = problem.title ?? null;
    this.detail = problem.detail ?? null;
    this.requestId = rid;
    this.errors = problem.errors ?? [];
  }
}

/** 401: the API key is missing, unknown or revoked. */
export class AuthenticationError extends ApiError {}
/** 404: the resource does not exist. */
export class NotFoundError extends ApiError {}
/** 422: a parameter was rejected; see `errors`. */
export class ValidationError extends ApiError {}
/** 5xx: the API failed and retries ran out. */
export class ServerError extends ApiError {}
/** 429: the rate limit was exceeded and retries ran out. */
export class RateLimitError extends ApiError {
  /** Seconds the API asked to wait, when it said. */
  retryAfter: number | null = null;
}

export function errorForStatus(status: number): typeof ApiError {
  if (status === 401) return AuthenticationError;
  if (status === 404) return NotFoundError;
  if (status === 422) return ValidationError;
  if (status === 429) return RateLimitError;
  if (status >= 500) return ServerError;
  return ApiError;
}
