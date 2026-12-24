import { QueryClient } from "@tanstack/react-query";
import { ApiError } from "./client";

const MAX_WAIT_SECONDS = 60;

/**
 * Client errors (4xx) are not retried: asking again gives the same answer. The one
 * exception is 429, where the API says when the same request will work.
 */
export function shouldRetry(failureCount: number, error: unknown): boolean {
  if (error instanceof ApiError) {
    if (error.status === 429) return failureCount < 3;
    if (error.status >= 400 && error.status < 500) return false;
  }
  return failureCount < 2;
}

export function retryDelay(failureCount: number, error: unknown): number {
  if (error instanceof ApiError && error.status === 429) {
    // Spread out, so a page's requests do not all come back in the same instant.
    return Math.min(error.retryAfter ?? 5, MAX_WAIT_SECONDS) * 1000 + Math.random() * 1500;
  }
  return Math.min(1000 * 2 ** failureCount, 30_000);
}

export function createQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 30_000,
        retry: shouldRetry,
        retryDelay,
        refetchOnWindowFocus: false,
      },
    },
  });
}
