import { Globe2 } from "lucide-react";
import { lazy, Suspense, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router";
import { SeverityBadge } from "@/components/severity";
import { Button } from "@/components/ui/button";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";
import { useEventPoints } from "@/features/events";
import { REGIONS } from "@/features/overview";
import { TIME_RANGES } from "@/features/shell";
import { formatInteger, formatRelative } from "@/lib/format";
import { clusterName, clusterPoints, type MapPoint } from "./clusters";
import { useDocumentTitle } from "@/lib/use-document-title";
import { isLowPowerDevice } from "./device";
import { feedFilters, parseFeedState } from "./filters";
import type { GlobeCenter } from "./simple-globe";
import { Chip, ChipRow, MobileHeading, MobilePage } from "./ui";

/** Located events drawn on a phone; fewer when the device asks to save data or has few cores. */
export const MAP_POINT_LIMIT = 1000;
export const LOW_POWER_POINT_LIMIT = 300;
const TOP_AREAS = 6;

// d3-geo and the land outline download only when the map is opened, not with the feed.
const SimpleGlobe = lazy(() => import("./simple-globe").then((m) => ({ default: m.SimpleGlobe })));

/**
 * The simplified globe page: clustered events on an SVG globe, and the same
 * clusters as a list, so nothing on the globe is reachable only by sight or touch.
 */
export function MobileMapPage() {
  useDocumentTitle("Map");
  const [params, setParams] = useSearchParams();
  const key = params.toString();
  const [now] = useState(() => new Date());
  const state = parseFeedState(params);
  const filters = useMemo(
    () => feedFilters(parseFeedState(new URLSearchParams(key)), now),
    [key, now],
  );
  const [lowPower] = useState(() => isLowPowerDevice());
  const points = useEventPoints(filters, lowPower ? LOW_POWER_POINT_LIMIT : MAP_POINT_LIMIT);
  const [center, setCenter] = useState<GlobeCenter>({ lat: 20, lon: 10 });
  const [selected, setSelected] = useState<string | null>(null);

  const clusters = useMemo(() => {
    const mapped: MapPoint[] = (points.data?.features ?? []).map((f) => ({
      id: f.properties.id,
      lon: f.geometry.coordinates[0] ?? 0,
      lat: f.geometry.coordinates[1] ?? 0,
      title: f.properties.title,
      category: f.properties.category,
      severity: f.properties.severity,
      occurredAt: f.properties.occurred_at,
      placeName: f.properties.place_name ?? null,
    }));
    return clusterPoints(mapped);
  }, [points.data]);
  const active = clusters.find((c) => c.key === selected) ?? null;
  const total = points.data?.total ?? 0;
  const shown = points.data?.features.length ?? 0;

  return (
    <MobilePage>
      <MobileHeading
        title="Map"
        description="A light globe: drag or use the arrows to turn it, tap a circle to list its events."
      />
      <ChipRow label="Time range">
        {TIME_RANGES.map((r) => (
          <Chip
            key={r.id}
            pressed={state.range === r.id}
            onClick={() => {
              const next = new URLSearchParams(params);
              next.set("range", r.id);
              setParams(next, { replace: true });
              setSelected(null);
            }}
          >
            {r.short}
          </Chip>
        ))}
      </ChipRow>
      <label className="flex items-center gap-2 text-sm text-foreground-muted">
        Center on
        <select
          defaultValue=""
          onChange={(e) => {
            const region = REGIONS.find((r) => r.id === e.target.value);
            if (region) setCenter({ lat: region.view.lat, lon: region.view.lon });
          }}
          className="min-h-11 flex-1 rounded-md border border-border bg-surface-2 px-3 text-base text-foreground focus-visible:focus-ring"
        >
          <option value="" disabled>
            Choose a region
          </option>
          {REGIONS.map((r) => (
            <option key={r.id} value={r.id}>
              {r.label}
            </option>
          ))}
        </select>
      </label>

      {points.isPending ? (
        <LoadingState label="Loading located events…" />
      ) : points.isError ? (
        <ErrorState
          title="Located events could not be loaded"
          description={points.error.message}
          action={
            <Button
              onClick={() => {
                void points.refetch();
              }}
            >
              Try again
            </Button>
          }
        />
      ) : (
        <>
          <Suspense
            fallback={<LoadingState label="Drawing the globe…" className="aspect-square" />}
          >
            <SimpleGlobe
              clusters={clusters}
              selectedKey={selected}
              onSelect={setSelected}
              center={center}
              onCenterChange={setCenter}
              label={`Globe with ${String(clusters.length)} event clusters. The list below has the same events.`}
            />
          </Suspense>
          <p className="type-small text-foreground-muted" role="status">
            {total === 0
              ? "No located events in this period."
              : points.data.truncated
                ? `Showing the newest ${formatInteger(shown)} of ${formatInteger(total)} located events${lowPower ? " (reduced for this device)" : ""}.`
                : `${formatInteger(total)} located events.`}
          </p>

          {active ? (
            <section aria-labelledby="cluster-title" className="flex flex-col gap-2">
              <div className="flex items-center justify-between gap-2">
                <h2 id="cluster-title" className="type-heading text-foreground">
                  {clusterName(active)}
                </h2>
                <Button
                  variant="ghost"
                  className="min-h-11"
                  onClick={() => {
                    setSelected(null);
                  }}
                >
                  Close
                </Button>
              </div>
              <ul className="flex flex-col gap-2">
                {active.points.map((p) => (
                  <li key={p.id}>
                    <Link
                      to={`/m/events/${p.id}`}
                      className="flex flex-col gap-1 rounded-lg border border-border-subtle bg-surface-1 p-3 focus-visible:focus-ring active:bg-surface-2"
                    >
                      <span className="flex items-center gap-2 text-xs text-foreground-muted">
                        <time dateTime={p.occurredAt}>{formatRelative(p.occurredAt, now)}</time>
                        <SeverityBadge level={p.severity} className="ml-auto" />
                      </span>
                      <span className="line-clamp-2 font-medium break-words text-foreground">
                        {p.title}
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
            </section>
          ) : clusters.length > 0 ? (
            <section aria-labelledby="areas-title" className="flex flex-col gap-2">
              <h2 id="areas-title" className="type-heading text-foreground">
                Busiest areas
              </h2>
              <ul className="flex flex-col gap-2">
                {clusters.slice(0, TOP_AREAS).map((c) => (
                  <li key={c.key}>
                    <button
                      type="button"
                      onClick={() => {
                        setSelected(c.key);
                        setCenter({ lat: c.lat, lon: c.lon });
                      }}
                      className="flex min-h-11 w-full items-center justify-between gap-2 rounded-lg border border-border-subtle bg-surface-1 px-3 py-2 text-left focus-visible:focus-ring active:bg-surface-2"
                    >
                      <span className="text-foreground">{clusterName(c)}</span>
                      <SeverityBadge level={c.severity} />
                    </button>
                  </li>
                ))}
              </ul>
            </section>
          ) : (
            <EmptyState
              kind="empty"
              title="Nothing to map"
              description="Try a longer time range."
            />
          )}

          <Link
            to={{ pathname: "/", search: `?range=${state.range}` }}
            className="flex min-h-11 items-center justify-center gap-2 rounded-md border border-border text-sm font-medium text-foreground hover:bg-surface-3 focus-visible:focus-ring"
          >
            <Globe2 aria-hidden="true" className="size-4" />
            Open the full 3D globe (desktop view)
          </Link>
        </>
      )}
    </MobilePage>
  );
}
