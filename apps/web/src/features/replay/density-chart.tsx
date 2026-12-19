import { categoryColorVar } from "@/features/events";
import { formatDateTime, formatInteger } from "@/lib/format";
import type { TimelineBucket } from "./api";
import { COVERAGE_LABEL } from "./labels";

const W = 960;
const H = 120;
const GAP_BAND = 8;
const BAND_CLASS: Record<Exclude<TimelineBucket["coverage"], "covered">, string> = {
  not_covered: "fill-warning",
  partial: "fill-warning opacity-50",
  unknown: "fill-foreground-subtle",
};

/**
 * Events per bucket as stacked bars by category. A band under the bars marks
 * buckets that no source was polled for, so an empty bar is not read as a quiet
 * period. Clicking a bar moves the playhead there.
 */
export function DensityChart({
  buckets,
  categoryOrder,
  index,
  onSeek,
  categoryName,
}: {
  buckets: TimelineBucket[];
  categoryOrder: string[];
  index: number;
  onSeek: (index: number) => void;
  categoryName: (slug: string) => string;
}) {
  const max = Math.max(1, ...buckets.map((b) => b.total));
  const slot = W / Math.max(buckets.length, 1);
  const barW = Math.max(slot - 1, 1);
  const plotH = H - GAP_BAND - 4;
  const gaps = buckets.filter((b) => b.coverage !== "covered").length;
  return (
    <figure className="flex flex-col gap-1">
      <svg
        viewBox={`0 0 ${String(W)} ${String(H)}`}
        preserveAspectRatio="none"
        role="img"
        aria-label={`Event density: ${String(buckets.length)} time steps, busiest ${formatInteger(max)} events; ${String(gaps)} steps without full source coverage`}
        className="h-32 w-full rounded-md border border-border bg-surface-1"
      >
        {buckets.map((bucket, i) => {
          const x = i * slot;
          let y = plotH;
          const parts = categoryOrder
            .map((c) => [c, bucket.by_category[c] ?? 0] as const)
            .filter(([, n]) => n > 0);
          return (
            <g
              key={bucket.start}
              className="cursor-pointer"
              onClick={() => {
                onSeek(i);
              }}
            >
              <rect x={x} y={0} width={slot} height={H} className="fill-transparent" />
              {i === index ? (
                <rect x={x} y={0} width={slot} height={plotH} className="fill-surface-3" />
              ) : null}
              {parts.map(([category, n]) => {
                const h = (n / max) * (plotH - 4);
                y -= h;
                return (
                  <rect
                    key={category}
                    x={x + 0.5}
                    y={y}
                    width={barW}
                    height={h}
                    style={{ fill: `var(${categoryColorVar(category)})` }}
                  />
                );
              })}
              {bucket.coverage !== "covered" ? (
                <rect
                  x={x}
                  y={H - GAP_BAND}
                  width={slot}
                  height={GAP_BAND}
                  className={BAND_CLASS[bucket.coverage]}
                />
              ) : null}
              <title>
                {`${formatDateTime(bucket.start)}: ${formatInteger(bucket.total)} events (${COVERAGE_LABEL[bucket.coverage]})${parts.length ? ` · ${parts.map(([c, n]) => `${categoryName(c)} ${String(n)}`).join(", ")}` : ""}`}
              </title>
            </g>
          );
        })}
        <rect
          x={index * slot}
          y={0}
          width={Math.max(slot, 2)}
          height={plotH}
          className="fill-none stroke-foreground"
          strokeWidth={1.5}
        />
      </svg>
      <figcaption className="flex flex-wrap items-center gap-x-4 gap-y-1 type-small text-foreground-muted">
        <span>Events per step by occurrence time (UTC).</span>
        <span className="flex items-center gap-1.5">
          <span aria-hidden="true" className="inline-block h-2 w-4 rounded-sm bg-warning" />
          No source polled for this period (missing events may not have been fetched)
        </span>
        <span className="flex items-center gap-1.5">
          <span
            aria-hidden="true"
            className="inline-block h-2 w-4 rounded-sm bg-warning opacity-50"
          />
          Partly polled
        </span>
        <span className="flex items-center gap-1.5">
          <span
            aria-hidden="true"
            className="inline-block h-2 w-4 rounded-sm bg-foreground-subtle"
          />
          Coverage unknown (a source did not record which period it polled)
        </span>
      </figcaption>
    </figure>
  );
}
