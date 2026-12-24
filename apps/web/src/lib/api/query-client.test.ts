import { ApiError } from "./client";
import { retryDelay, shouldRetry } from "./query-client";

describe("query retries", () => {
  it("waits as long as a busy API asks, within bounds", () => {
    const busy = new ApiError("Too many requests", 429, "rate_limited", undefined, 12);
    expect(shouldRetry(0, busy)).toBe(true);
    expect(shouldRetry(3, busy)).toBe(false);
    expect(retryDelay(0, busy)).toBeGreaterThanOrEqual(12_000);
    expect(retryDelay(0, busy)).toBeLessThan(14_000);
    expect(retryDelay(0, new ApiError("", 429, undefined, undefined, 9_999))).toBeLessThan(62_000);
  });

  it("does not repeat other client errors", () => {
    expect(shouldRetry(0, new ApiError("Not found", 404))).toBe(false);
  });

  it("retries server and network errors twice with a growing delay", () => {
    const down = new ApiError("Unavailable", 503);
    expect([0, 1, 2].map((n) => shouldRetry(n, down))).toEqual([true, true, false]);
    expect(retryDelay(1, down)).toBeGreaterThan(retryDelay(0, down));
  });
});
