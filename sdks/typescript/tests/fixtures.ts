/**
 * SYNTHETIC API responses for SDK tests (ADR-0010). Shaped like the public
 * API's documents; every value is made up and labelled.
 */
import type { EventDetail, Earthquake, Event, Provider, Source } from "../src/index.js";

export const EVENT_ID = "0193f3a0-0000-7000-8000-000000000001";

export const SOURCE: Source = {
  slug: "synthetic-source",
  name: "SYNTHETIC test source",
  license: "SYNTHETIC license",
  attribution: "SYNTHETIC attribution",
  homepage_url: null,
  terms_url: null,
  source_type: "primary",
};

export function event(index = 1): Event {
  const value: Event = {
    id: `0193f3a0-0000-7000-8000-${String(index).padStart(12, "0")}`,
    title: `SYNTHETIC event ${index}`,
    description: "SYNTHETIC fixture, not a real event",
    category: { slug: "natural-hazard", name: "Natural hazard" },
    subcategory: { slug: "earthquake", name: "Earthquake" },
    status: "active",
    occurred_at: "2026-12-01T00:00:00Z",
    occurred_on_day_only: false,
    occurred_until: null,
    published_at: null,
    last_updated_at: "2026-12-01T00:05:00Z",
    severity: { level: "moderate", native: "5.1", unit: "magnitude" },
    country: { code: "JP", name: "Japan", method: "source" },
    location: { lat: 35, lon: 139, precision: "exact", place_name: null },
    source: SOURCE,
    source_url: "https://example.org/synthetic",
  };
  return value;
}

export function detail(): EventDetail {
  return {
    ...event(1),
    first_seen_at: "2026-12-01T00:01:00Z",
    last_seen_at: "2026-12-01T00:05:00Z",
    confidence: null,
    locations: [],
    evidence: [],
    source_records: [],
  } as unknown as EventDetail;
}

export function quake(index = 1): Earthquake {
  const value: Earthquake = {
    ...event(index),
    earthquake: {
      magnitude: 5.1,
      magnitude_type: "mw",
      depth_km: 10,
      review_status: "reviewed",
      tsunami_flag: false,
      felt_reports: null,
      significance: null,
      pager_alert: null,
      mmi: null,
    },
  };
  return value;
}

export function provider(): Provider {
  return { slug: "synthetic-source", name: "SYNTHETIC provider", enabled: true } as Provider;
}

export function page<T>(items: T[], nextCursor: string | null = null) {
  return { items, page: { next_cursor: nextCursor, limit: 50 }, sources: [SOURCE] };
}

export function ok(data: unknown, requestId = "req-1"): Response {
  return Response.json({ data, meta: { request_id: requestId } });
}

export function problem(
  status: number,
  code: string,
  extra: Record<string, unknown> = {},
  headers: Record<string, string> = {},
): Response {
  return new Response(
    JSON.stringify({ title: "Error", status, code, request_id: "req-err", ...extra }),
    { status, headers: { "Content-Type": "application/problem+json", ...headers } },
  );
}
