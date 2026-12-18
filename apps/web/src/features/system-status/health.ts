import type { BadgeProps } from "@/components/ui/badge";
import type { ProviderHealth, ProviderStatus, Readiness } from "./api";

export const HEALTH_LABELS: Record<ProviderHealth, string> = {
  disabled: "Disabled",
  not_configured: "Not configured",
  unknown: "No fetch yet",
  healthy: "Healthy",
  degraded: "Degraded",
  down: "Down",
  rate_limited: "Rate limited",
};

export const HEALTH_TONES: Record<ProviderHealth, NonNullable<BadgeProps["tone"]>> = {
  disabled: "outline",
  not_configured: "warning",
  unknown: "neutral",
  healthy: "success",
  degraded: "warning",
  down: "danger",
  rate_limited: "warning",
};

/** Whether a provider currently delivers data. */
export function isProviderServing(provider: ProviderStatus): boolean {
  return provider.enabled && provider.health.status === "healthy";
}

export type NotificationLevel = "danger" | "warning" | "info";

export interface SystemNotification {
  id: string;
  level: NotificationLevel;
  title: string;
  detail: string;
  /** When the condition was observed, if the API reports it (ISO 8601). */
  at: string | null;
}

const LEVEL_RANK: Record<NotificationLevel, number> = { danger: 0, warning: 1, info: 2 };

/**
 * Notifications derived from real system state: the API's readiness and each
 * enabled provider's observed health. Nothing here is invented: no state, no
 * notification.
 */
export function deriveNotifications(input: {
  readiness: Readiness | undefined;
  readinessFailed: boolean;
  providers: readonly ProviderStatus[] | undefined;
}): SystemNotification[] {
  const items: SystemNotification[] = [];

  if (input.readinessFailed) {
    items.push({
      id: "api-unreachable",
      level: "danger",
      title: "API unreachable",
      detail: "The WorldNexus API did not answer. Data on every page may be missing or stale.",
      at: null,
    });
  } else if (input.readiness?.status === "unavailable") {
    const down = Object.entries(input.readiness.checks)
      .filter(([, check]) => check.status !== "ok")
      .map(([name]) => name);
    items.push({
      id: "api-not-ready",
      level: "danger",
      title: "API dependency unavailable",
      detail: `Not answering: ${down.join(", ")}.`,
      at: null,
    });
  }

  for (const provider of input.providers ?? []) {
    if (!provider.enabled) continue;
    const { health } = provider;
    const name = provider.name;
    switch (health.status) {
      case "down":
        items.push({
          id: `provider-${provider.slug}`,
          level: "danger",
          title: `${name} is down`,
          detail: health.last_error_message
            ? `${String(health.consecutive_failures)} failed fetches in a row. Last error: ${health.last_error_message}`
            : `${String(health.consecutive_failures)} failed fetches in a row.`,
          at: health.last_failure_at,
        });
        break;
      case "degraded":
        items.push({
          id: `provider-${provider.slug}`,
          level: "warning",
          title: `${name} is degraded`,
          detail: health.last_error_message ?? "Recent fetches failed.",
          at: health.last_failure_at,
        });
        break;
      case "rate_limited":
        items.push({
          id: `provider-${provider.slug}`,
          level: "warning",
          title: `${name} is rate limited`,
          detail: "The provider asked WorldNexus to wait before fetching again.",
          at: health.rate_limited_until,
        });
        break;
      case "not_configured":
        items.push({
          id: `provider-${provider.slug}`,
          level: "warning",
          title: `${name} is not configured`,
          detail: "It is enabled but a required credential is missing.",
          at: null,
        });
        break;
      case "unknown":
        items.push({
          id: `provider-${provider.slug}`,
          level: "info",
          title: `${name} has not fetched yet`,
          detail: "It is enabled; its first fetch has not been recorded.",
          at: null,
        });
        break;
      case "healthy":
      case "disabled":
        break;
    }
  }

  return items.sort((a, b) => LEVEL_RANK[a.level] - LEVEL_RANK[b.level]);
}
