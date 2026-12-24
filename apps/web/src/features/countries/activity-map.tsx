import { geoEquirectangular, geoPath } from "d3-geo";
import { useMemo, type KeyboardEvent } from "react";
import { useLand } from "@/lib/land";
import type { CountryActivity } from "./api";
import { project } from "./labels";

const WIDTH = 720;
const HEIGHT = 360;

/** The same projection as `project`, for the outlines of the land. */
const landPath = geoPath(
  geoEquirectangular()
    .scale(WIDTH / (2 * Math.PI))
    .translate([WIDTH / 2, HEIGHT / 2]),
);

/**
 * A geographic country selector: each country with located events is a dot at the mean
 * of its events' precise points (equirectangular, on Natural Earth land), sized by event count.
 * Dots are keyboard-reachable links; the searchable list beside it covers every country.
 */
export function ActivityMap({
  countries,
  onOpen,
}: {
  countries: CountryActivity[];
  onOpen: (code: string) => void;
}) {
  const land = useLand();
  const outline = useMemo(() => (land ? (landPath(land) ?? "") : ""), [land]);
  const located = countries.filter((c) => c.lat !== null && c.lon !== null);
  const max = Math.max(1, ...located.map((c) => c.events));
  return (
    <svg
      viewBox={`0 0 ${String(WIDTH)} ${String(HEIGHT)}`}
      role="group"
      aria-label={`Map of ${String(located.length)} countries with located events`}
      className="h-auto w-full rounded-md border border-border bg-surface-1"
    >
      <path aria-hidden="true" d={outline} className="fill-surface-3" />
      <g aria-hidden="true" className="text-border-subtle">
        {[-60, -30, 0, 30, 60].map((lat) => {
          const { y } = project(lat, 0, WIDTH, HEIGHT);
          return <line key={lat} x1={0} x2={WIDTH} y1={y} y2={y} stroke="currentColor" />;
        })}
        {[-120, -60, 0, 60, 120].map((lon) => {
          const { x } = project(0, lon, WIDTH, HEIGHT);
          return <line key={lon} x1={x} x2={x} y1={0} y2={HEIGHT} stroke="currentColor" />;
        })}
      </g>
      {located.map((country) => {
        const { x, y } = project(country.lat ?? 0, country.lon ?? 0, WIDTH, HEIGHT);
        const r = 3 + 9 * Math.sqrt(country.events / max);
        const open = () => {
          onOpen(country.code);
        };
        const onKeyDown = (event: KeyboardEvent<SVGGElement>) => {
          if (event.key === "Enter" || event.key === " ") {
            event.preventDefault();
            open();
          }
        };
        return (
          <g
            key={country.code}
            role="link"
            tabIndex={0}
            aria-label={`${country.name}: ${String(country.events)} events`}
            onClick={open}
            onKeyDown={onKeyDown}
            className="cursor-pointer outline-none [&:focus-visible>circle]:stroke-focus-ring"
          >
            <circle
              cx={x}
              cy={y}
              r={r}
              strokeWidth={2}
              className="fill-accent-subtle stroke-accent hover:fill-accent"
            >
              <title>{`${country.name}: ${String(country.events)} events`}</title>
            </circle>
          </g>
        );
      })}
    </svg>
  );
}
