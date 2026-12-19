import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import type { EventStats } from "@/features/events";
import { formatDateTime, formatInteger, formatShortDateTime } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { TimeWindow } from "./overview-state";

interface TimelineProps {
  timeline: EventStats["timeline"] | undefined;
  loading: boolean;
  failed: boolean;
  selected: TimeWindow | null;
  onSelect: (window: TimeWindow | null) => void;
}

function bucketWindow(start: string, seconds: number): TimeWindow {
  const from = new Date(start);
  return {
    start: from.toISOString(),
    end: new Date(from.getTime() + seconds * 1000).toISOString(),
  };
}

/**
 * Events per time bucket over the selected range. Clicking a bar narrows the
 * globe, counts and panels to that slice; clicking it again shows the whole range.
 */
export function Timeline({ timeline, loading, failed, selected, onSelect }: TimelineProps) {
  if (!timeline) {
    return (
      <div className="flex h-24 items-center border-t border-border-subtle bg-surface-1 px-3">
        {loading ? (
          <Skeleton className="h-14 w-full" aria-label="Loading timeline" />
        ) : (
          <p className="type-small text-foreground-muted">
            {failed ? "The timeline is unavailable right now." : "No timeline."}
          </p>
        )}
      </div>
    );
  }
  const { buckets, bucket_seconds: seconds } = timeline;
  const max = Math.max(1, ...buckets.map((b) => b.count));
  const first = buckets[0];
  const last = buckets.at(-1);
  return (
    <section
      aria-label="Timeline"
      className="flex shrink-0 flex-col gap-1 border-t border-border-subtle bg-surface-1 px-3 pt-2 pb-1.5"
    >
      <div className="flex items-center justify-between gap-2">
        <h2 className="type-label text-foreground-muted">Events over time</h2>
        {selected ? (
          <Button
            size="xs"
            variant="ghost"
            onClick={() => {
              onSelect(null);
            }}
          >
            Show whole range
          </Button>
        ) : (
          <span className="type-small text-foreground-subtle">Click a bar to focus on it</span>
        )}
      </div>
      <div role="group" aria-label="Events per time bucket" className="flex h-14 items-end gap-px">
        {buckets.map((bucket) => {
          const window = bucketWindow(bucket.start, seconds);
          const active = selected?.start === window.start;
          const dimmed = selected !== null && !active;
          return (
            <button
              key={bucket.start}
              type="button"
              aria-pressed={active}
              aria-label={`${formatInteger(bucket.count)} events from ${formatDateTime(bucket.start)}`}
              title={`${formatInteger(bucket.count)} events · ${formatDateTime(bucket.start)}`}
              onClick={() => {
                onSelect(active ? null : window);
              }}
              className="group flex h-full min-w-0 flex-1 items-end focus-visible:focus-ring"
            >
              <span
                className={cn(
                  "w-full rounded-t-xs transition-colors",
                  bucket.count === 0 ? "bg-chart-grid" : "bg-chart-1 group-hover:bg-accent",
                  active && "bg-accent",
                  dimmed && "opacity-40",
                )}
                style={{ height: `${String(Math.max(2, (bucket.count / max) * 100))}%` }}
              />
            </button>
          );
        })}
      </div>
      {first && last ? (
        <div className="flex justify-between type-small text-foreground-subtle tabular-nums">
          <span>{formatShortDateTime(first.start)}</span>
          <span>max {formatInteger(max)} per bar</span>
          <span>{formatShortDateTime(last.start)}</span>
        </div>
      ) : null}
    </section>
  );
}
