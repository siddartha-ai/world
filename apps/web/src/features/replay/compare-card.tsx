import { useId } from "react";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardHeading,
  CardTitle,
} from "@/components/ui/card";
import { ErrorState } from "@/components/ui/states";
import { Skeleton } from "@/components/ui/skeleton";
import type { EventFilterParams } from "@/features/events";
import { formatDateTime, formatInteger } from "@/lib/format";
import { useTimeline, type EventTimeline } from "./api";
import { fromInputValue, toInputValue } from "./replay-state";

function totals(t: EventTimeline | undefined): Map<string, number> {
  return new Map((t?.by_category ?? []).map((c) => [c.category, c.events]));
}

function signed(n: number): string {
  return `${n > 0 ? "+" : ""}${formatInteger(n)}`;
}

function gapShare(t: EventTimeline | undefined): number {
  if (!t || t.buckets.length === 0) return 0;
  return t.buckets.filter((b) => b.coverage !== "covered").length / t.buckets.length;
}

/** Category totals of the replayed period next to another period of your choice. */
export function CompareCard({
  filters,
  period,
  other,
  onOtherChange,
  categoryName,
}: {
  filters: EventFilterParams;
  period: { start: string; end: string };
  other: { start: string; end: string };
  onOtherChange: (next: { start: string; end: string }) => void;
  categoryName: (slug: string) => string;
}) {
  const a = useTimeline({ ...filters, ...period });
  const b = useTimeline({ ...filters, ...other });
  const startId = useId();
  const endId = useId();
  const ta = totals(a.data);
  const tb = totals(b.data);
  const categories = [...new Set([...ta.keys(), ...tb.keys()])].sort(
    (x, y) => (ta.get(y) ?? 0) + (tb.get(y) ?? 0) - ((ta.get(x) ?? 0) + (tb.get(x) ?? 0)),
  );
  const cell = "border-b border-border-subtle px-2 py-1.5 text-left";
  const input =
    "h-8 rounded-md border border-border bg-surface-1 px-2 text-sm text-foreground focus-visible:focus-ring";
  const invalid = Date.parse(other.end) <= Date.parse(other.start);

  return (
    <Card>
      <CardHeader>
        <CardHeading>
          <CardTitle>Compare two periods</CardTitle>
          <CardDescription>
            Recorded events by category, same filters. Counts reflect what connected sources
            provided; a period with less source coverage will show fewer events.
          </CardDescription>
        </CardHeading>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        <div className="flex flex-wrap items-end gap-3">
          <div className="flex flex-col gap-0.5">
            <label htmlFor={startId} className="type-small text-foreground-subtle">
              Other period start (UTC)
            </label>
            <input
              id={startId}
              type="datetime-local"
              value={toInputValue(other.start)}
              onChange={(e) => {
                const start = fromInputValue(e.target.value);
                if (start) onOtherChange({ ...other, start });
              }}
              className={input}
            />
          </div>
          <div className="flex flex-col gap-0.5">
            <label htmlFor={endId} className="type-small text-foreground-subtle">
              Other period end (UTC)
            </label>
            <input
              id={endId}
              type="datetime-local"
              value={toInputValue(other.end)}
              onChange={(e) => {
                const end = fromInputValue(e.target.value);
                if (end) onOtherChange({ ...other, end });
              }}
              className={input}
            />
          </div>
        </div>
        {invalid ? (
          <p role="alert" className="type-small text-danger">
            The other period must end after it starts.
          </p>
        ) : a.isError || b.isError ? (
          <ErrorState density="compact" title="Could not load one of the periods" />
        ) : a.isPending || b.isPending ? (
          <Skeleton className="h-32 w-full" />
        ) : (
          <div
            role="region"
            aria-label="Comparison table"
            tabIndex={0}
            className="overflow-x-auto focus-visible:focus-ring"
          >
            <table className="w-full min-w-md border-collapse text-sm">
              <caption className="sr-only">Events by category in two periods</caption>
              <thead>
                <tr>
                  <th scope="col" className={`${cell} text-foreground-muted`}>
                    Category
                  </th>
                  <th scope="col" className={`${cell} text-foreground-muted`}>
                    Replayed period
                    <span className="block font-normal type-small text-foreground-subtle">
                      {formatDateTime(period.start)} to {formatDateTime(period.end)}
                    </span>
                  </th>
                  <th scope="col" className={`${cell} text-foreground-muted`}>
                    Other period
                    <span className="block font-normal type-small text-foreground-subtle">
                      {formatDateTime(other.start)} to {formatDateTime(other.end)}
                    </span>
                  </th>
                  <th scope="col" className={`${cell} text-foreground-muted`}>
                    Difference
                  </th>
                </tr>
              </thead>
              <tbody>
                {categories.map((c) => {
                  const x = ta.get(c) ?? 0;
                  const y = tb.get(c) ?? 0;
                  return (
                    <tr key={c}>
                      <th scope="row" className={`${cell} font-normal text-foreground`}>
                        {categoryName(c)}
                      </th>
                      <td className={`${cell} font-mono text-xs`}>{formatInteger(x)}</td>
                      <td className={`${cell} font-mono text-xs`}>{formatInteger(y)}</td>
                      <td className={`${cell} font-mono text-xs`}>{signed(x - y)}</td>
                    </tr>
                  );
                })}
                <tr>
                  <th scope="row" className={`${cell} font-medium text-foreground`}>
                    All
                  </th>
                  <td className={`${cell} font-mono text-xs`}>{formatInteger(a.data.total)}</td>
                  <td className={`${cell} font-mono text-xs`}>{formatInteger(b.data.total)}</td>
                  <td className={`${cell} font-mono text-xs`}>
                    {signed(a.data.total - b.data.total)}
                  </td>
                </tr>
                <tr>
                  <th scope="row" className={`${cell} font-normal text-foreground-muted`}>
                    Steps without full source coverage
                  </th>
                  <td className={`${cell} font-mono text-xs`}>
                    {Math.round(gapShare(a.data) * 100)}%
                  </td>
                  <td className={`${cell} font-mono text-xs`}>
                    {Math.round(gapShare(b.data) * 100)}%
                  </td>
                  <td className={cell} />
                </tr>
              </tbody>
            </table>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
