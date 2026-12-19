import { Skeleton } from "@/components/ui/skeleton";
import type { EventStats } from "@/features/events";
import { formatInteger } from "@/lib/format";

interface StatTilesProps {
  stats: EventStats | undefined;
  loading: boolean;
  failed: boolean;
  /** "in the last 24 hours", "in the selected slice"… */
  windowLabel: string;
}

interface Tile {
  label: string;
  value: (s: EventStats) => number;
  hint: string;
}

/** The four headline counts. Every value is a database count from the stats API. */
export function StatTiles({ stats, loading, failed, windowLabel }: StatTilesProps) {
  const tiles: Tile[] = [
    { label: "Events detected", value: (s) => s.events_detected, hint: windowLabel },
    { label: "Earthquakes monitored", value: (s) => s.earthquakes, hint: windowLabel },
    {
      label: "Active weather alerts",
      value: (s) => s.active_weather_alerts,
      hint: "still in effect or forecast",
    },
    {
      label: "Countries represented",
      value: (s) => s.countries_represented,
      hint: windowLabel,
    },
  ];
  return (
    <dl className="grid grid-cols-2 gap-px border-b border-border-subtle bg-border-subtle lg:grid-cols-4">
      {tiles.map((tile) => (
        <div key={tile.label} className="flex min-w-0 flex-col gap-0.5 bg-surface-1 px-3 py-2">
          <dt className="type-small text-foreground-muted">{tile.label}</dt>
          <dd className="type-heading text-foreground tabular-nums">
            {stats ? (
              formatInteger(tile.value(stats))
            ) : loading ? (
              <Skeleton className="my-1 h-6 w-14" aria-label="Loading" />
            ) : (
              <span className="text-foreground-subtle" title="Unavailable">
                —
              </span>
            )}
          </dd>
          <dd className="type-small truncate text-foreground-subtle">
            {failed && !stats ? "Unavailable right now" : tile.hint}
          </dd>
        </div>
      ))}
    </dl>
  );
}
