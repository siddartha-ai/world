import type { ProviderStatus } from "./api";
import { deriveNotifications } from "./health";

// Test input only: an invented provider shaped like the API's ProviderStatus.
function provider(
  slug: string,
  enabled: boolean,
  health: Partial<ProviderStatus["health"]>,
): ProviderStatus {
  return {
    slug,
    name: `Fixture ${slug}`,
    description: "fixture",
    domain: "events",
    publisher: "fixture",
    homepage_url: "https://example.org/",
    documentation_url: "https://example.org/docs",
    terms_url: "https://example.org/terms",
    review_doc: "docs/data-sources/fixture.md",
    attribution: { text: "fixture", url: null, license: "fixture", license_url: null },
    access: { model: "open", rate_limits: [], notes: null, pricing_url: null },
    auth: { kind: "none", required: false, credentials_configured: false },
    enabled,
    config_errors: [],
    health: {
      status: "healthy",
      last_attempt_at: null,
      last_success_at: null,
      last_failure_at: null,
      consecutive_failures: 0,
      last_error_code: null,
      last_error_message: null,
      rate_limited_until: null,
      ...health,
    },
  };
}

describe("deriveNotifications", () => {
  it("is empty when everything is healthy", () => {
    expect(
      deriveNotifications({
        readiness: { status: "ok", checks: {} },
        readinessFailed: false,
        providers: [provider("a", true, {}), provider("b", false, { status: "disabled" })],
      }),
    ).toEqual([]);
  });

  it("reports an unreachable API first", () => {
    const items = deriveNotifications({
      readiness: undefined,
      readinessFailed: true,
      providers: [provider("a", true, { status: "degraded" })],
    });
    expect(items.map((i) => i.id)).toEqual(["api-unreachable", "provider-a"]);
  });

  it("names the failing dependencies", () => {
    const [item] = deriveNotifications({
      readiness: {
        status: "unavailable",
        checks: {
          database: { status: "ok", latency_ms: 1 },
          redis: { status: "unavailable", latency_ms: 3000 },
        },
      },
      readinessFailed: false,
      providers: [],
    });
    expect(item?.detail).toBe("Not answering: redis.");
  });

  it("orders provider problems by level and ignores disabled providers", () => {
    const items = deriveNotifications({
      readiness: undefined,
      readinessFailed: false,
      providers: [
        provider("new", true, { status: "unknown" }),
        provider("slow", true, {
          status: "rate_limited",
          rate_limited_until: "2026-01-01T00:00:00Z",
        }),
        provider("off", false, { status: "down" }),
        provider("dead", true, {
          status: "down",
          consecutive_failures: 5,
          last_error_message: "timeout",
        }),
      ],
    });
    expect(items.map((i) => [i.id, i.level])).toEqual([
      ["provider-dead", "danger"],
      ["provider-slow", "warning"],
      ["provider-new", "info"],
    ]);
    expect(items[0]?.detail).toBe("5 failed fetches in a row. Last error: timeout");
  });
});
