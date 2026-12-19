import type { CountryProfile } from "./api";

const HEIGHT = 80;

/** Events per day as bars; days without events stay empty so gaps are visible. */
export function TimelineChart({ timeline }: { timeline: CountryProfile["timeline"] }) {
  const max = Math.max(1, ...timeline.map((d) => d.total));
  const width = Math.max(timeline.length * 6, 120);
  const total = timeline.reduce((sum, d) => sum + d.total, 0);
  const first = timeline[0];
  const last = timeline.at(-1);
  return (
    <figure className="flex flex-col gap-1">
      <svg
        viewBox={`0 0 ${String(width)} ${String(HEIGHT)}`}
        preserveAspectRatio="none"
        role="img"
        aria-label={`${String(total)} events over ${String(timeline.length)} days; busiest day ${String(max)}`}
        className="h-20 w-full rounded-md border border-border bg-surface-1"
      >
        {timeline.map((day, i) => {
          const h = (day.total / max) * (HEIGHT - 6);
          return (
            <rect
              key={day.date}
              x={i * (width / timeline.length) + 1}
              y={HEIGHT - h}
              width={Math.max(width / timeline.length - 2, 1)}
              height={h}
              className="fill-chart-1"
            >
              <title>{`${day.date}: ${String(day.total)} events`}</title>
            </rect>
          );
        })}
      </svg>
      {first && last ? (
        <figcaption className="flex justify-between type-small text-foreground-subtle">
          <span>{first.date}</span>
          <span>Events per day (UTC), by occurrence time</span>
          <span>{last.date}</span>
        </figcaption>
      ) : null}
    </figure>
  );
}
