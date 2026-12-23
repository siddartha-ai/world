import { formatDateTime, formatInteger, formatShortDateTime } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { NewsStats } from "./api";

/** Headlines per time bucket as bars, with the same numbers in a table underneath. */
export function CoverageChart({ stats }: { stats: NewsStats }) {
  const { buckets } = stats;
  const max = Math.max(1, ...buckets.map((b) => b.stories));
  return (
    <figure className="flex flex-col gap-1">
      <div
        role="img"
        aria-label={`${formatInteger(stats.stories)} headlines over ${formatInteger(buckets.length)} periods; most in one period: ${formatInteger(Math.max(0, ...buckets.map((b) => b.stories)))}`}
        className="flex h-16 items-end gap-px"
      >
        {buckets.map((bucket) => (
          <span
            key={bucket.start}
            title={`${formatInteger(bucket.stories)} headlines · from ${formatDateTime(bucket.start)}`}
            className={cn(
              "min-w-0 flex-1 rounded-t-xs",
              bucket.stories === 0 ? "bg-chart-grid" : "bg-chart-1",
            )}
            style={{ height: `${String(Math.max(2, (bucket.stories / max) * 100))}%` }}
          />
        ))}
      </div>
      <div
        aria-hidden="true"
        className="flex justify-between gap-2 whitespace-nowrap type-small text-foreground-subtle tabular-nums"
      >
        <span>{formatShortDateTime(stats.start)}</span>
        <span>{formatShortDateTime(stats.end)}</span>
      </div>
      <figcaption className="type-small text-foreground-subtle">
        Up to {formatInteger(max)} in one bar, by the time GDELT read them. An empty bar can also
        mean headlines were not being collected then.
      </figcaption>
      <details className="type-small text-foreground-muted">
        <summary className="w-fit cursor-pointer focus-visible:focus-ring">Show as table</summary>
        <div className="mt-1 max-h-48 overflow-y-auto">
          <table className="w-full text-left tabular-nums">
            <thead>
              <tr className="text-foreground-subtle">
                <th scope="col" className="py-0.5 font-medium">
                  From
                </th>
                <th scope="col" className="py-0.5 text-right font-medium">
                  Headlines
                </th>
              </tr>
            </thead>
            <tbody>
              {buckets.map((bucket) => (
                <tr key={bucket.start} className="border-t border-border-subtle">
                  <td className="py-0.5">{formatDateTime(bucket.start)}</td>
                  <td className="py-0.5 text-right">{formatInteger(bucket.stories)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </figure>
  );
}
