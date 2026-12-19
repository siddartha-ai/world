import { Radio } from "lucide-react";
import { Link } from "react-router";
import { Card, CardContent, CardHeader, CardHeading, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import type { EventStats } from "@/features/events";
import { ProviderHealthBadge, useProviders } from "@/features/system-status";
import { formatInteger, formatRelative } from "@/lib/format";

interface SourcesPanelProps {
  bySource: EventStats["by_source"] | undefined;
}

/**
 * Enabled providers with their health and what they contributed in the
 * window. A provider that is down shows here; the rest of the dashboard
 * keeps showing what the other sources stored.
 */
export function SourcesPanel({ bySource }: SourcesPanelProps) {
  const providers = useProviders();
  const counts = new Map((bySource ?? []).map((s) => [s.source.slug, s]));
  const enabled = (providers.data ?? []).filter((p) => p.enabled);
  return (
    <Card>
      <CardHeader>
        <CardHeading>
          <CardTitle className="flex items-center gap-1.5">
            <Radio aria-hidden="true" className="size-4 text-foreground-subtle" />
            Data sources
          </CardTitle>
        </CardHeading>
      </CardHeader>
      <CardContent className="p-0">
        {providers.isPending ? (
          <div className="p-3" aria-label="Loading data sources">
            <Skeleton className="h-9 w-full" />
          </div>
        ) : providers.isError ? (
          <p className="px-3 py-3 type-small text-foreground-muted">
            Provider status is unavailable right now.
          </p>
        ) : enabled.length === 0 ? (
          <p className="px-3 py-3 type-small text-foreground-muted">
            No data providers are enabled. See{" "}
            <Link to="/developers" className="text-accent underline-offset-2 hover:underline">
              Developer Platform
            </Link>
            .
          </p>
        ) : (
          <ul className="divide-y divide-border-subtle">
            {enabled.map((provider) => {
              const contributed = counts.get(provider.slug);
              return (
                <li key={provider.slug} className="flex flex-col gap-0.5 px-3 py-2">
                  <span className="flex items-center justify-between gap-2">
                    <span className="truncate type-body text-foreground">{provider.name}</span>
                    <ProviderHealthBadge status={provider.health.status} />
                  </span>
                  <span className="type-small text-foreground-subtle">
                    {contributed
                      ? `${formatInteger(contributed.count)} events in view · last seen ${formatRelative(contributed.last_seen_at)}`
                      : "No events in view"}
                    {provider.health.last_success_at
                      ? ` · fetched ${formatRelative(provider.health.last_success_at)}`
                      : ""}
                  </span>
                </li>
              );
            })}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}
