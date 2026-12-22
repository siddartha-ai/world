import { Download, History, Pause, Play, Share2, SkipBack, SkipForward } from "lucide-react";
import { useEffect, useId, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardActions,
  CardContent,
  CardDescription,
  CardHeader,
  CardHeading,
  CardTitle,
} from "@/components/ui/card";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { Skeleton } from "@/components/ui/skeleton";
import {
  CategoryBadge,
  EventDetailDrawer,
  useCategories,
  type EventFilterParams,
} from "@/features/events";
import { GlobePanel, toEventPoints } from "@/features/overview";
import { PageContainer, PageHeader, useCountries } from "@/features/shell";
import { formatDateTime, formatInteger } from "@/lib/format";
import {
  exportUrl,
  useTimeline,
  useWindowEvents,
  useWindowPoints,
  type TimelineBucket,
} from "./api";
import { CompareCard } from "./compare-card";
import { DensityChart } from "./density-chart";
import { COVERAGE_LABEL } from "./labels";
import {
  SPEEDS,
  clampIndex,
  fromInputValue,
  nextIndex,
  parseParams,
  previousPeriod,
  stepDelay,
  toInputValue,
  writeParams,
  type ReplayParams,
  type Speed,
} from "./replay-state";

const field =
  "h-8 rounded-md border border-border bg-surface-1 px-2 text-sm text-foreground focus-visible:focus-ring";

/** /replay: play back recorded events over a period, synced with the globe. */
export function ReplayPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [now] = useState(() => Date.now());
  const state = useMemo(() => parseParams(searchParams, now), [searchParams, now]);
  const update = (next: Partial<ReplayParams>) => {
    setSearchParams((p) => writeParams(p, next), { replace: true });
  };
  const categories = useCategories();
  const categoryName = (slug: string) =>
    categories.data?.find((c) => c.slug === slug)?.name ?? slug;

  const filters: EventFilterParams = {
    categories: state.categories,
    countries: state.country ? [state.country] : [],
  };
  const timeline = useTimeline({ ...filters, start: state.start, end: state.end });
  const buckets = timeline.data?.buckets ?? [];

  const [index, setIndex] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [periodKey, setPeriodKey] = useState(`${state.start}|${state.end}`);
  if (periodKey !== `${state.start}|${state.end}`) {
    // A new period starts the playhead again.
    setPeriodKey(`${state.start}|${state.end}`);
    setIndex(0);
    setPlaying(false);
  }
  const at = clampIndex(index, buckets.length);
  const bucket: TimelineBucket | undefined = buckets[at];

  if (playing && at >= buckets.length - 1) {
    // Reached the last step: stop there.
    setPlaying(false);
  }

  useEffect(() => {
    if (!playing) return;
    const timer = setInterval(() => {
      setIndex((i) => nextIndex(i, buckets.length) ?? i);
    }, stepDelay(state.speed));
    return () => {
      clearInterval(timer);
    };
  }, [playing, state.speed, buckets.length]);

  const windowFilters: EventFilterParams = bucket
    ? {
        ...filters,
        start: state.trail === "cumulative" ? state.start : bucket.start,
        end: bucket.end,
      }
    : filters;
  const points = useWindowPoints(windowFilters, bucket !== undefined);
  const events = useWindowEvents(
    { ...filters, start: bucket?.start, end: bucket?.end },
    bucket !== undefined,
  );
  const drawable = useMemo(() => toEventPoints(points.data?.features ?? []), [points.data]);
  const [selected, setSelected] = useState<string | null>(null);
  const [other, setOther] = useState(() => previousPeriod(state.start, state.end));
  const categoryOrder = (timeline.data?.by_category ?? []).map((c) => c.category);

  return (
    <PageContainer>
      <PageHeader
        title="Historical Replay"
        icon={<History aria-hidden="true" />}
        description="Replay how recorded events unfolded over a period, by occurrence time. Only events WorldNexus stored from connected sources are shown; gaps in source coverage are marked."
        actions={
          <Button size="sm" variant="secondary" asChild>
            <a href={exportUrl({ ...filters, start: state.start, end: state.end })} download>
              <Download aria-hidden="true" />
              Export CSV
            </a>
          </Button>
        }
      />
      <Controls
        state={state}
        update={update}
        categories={(categories.data ?? []).map((c) => ({ slug: c.slug, name: c.name }))}
      />
      <Card>
        <CardHeader>
          <CardHeading>
            <CardTitle>Timeline</CardTitle>
            <CardDescription>
              {timeline.data
                ? `${formatInteger(timeline.data.total)} events · steps of ${stepLabel(timeline.data.bucket_seconds)}`
                : "Loading…"}
            </CardDescription>
          </CardHeading>
          <CardActions>
            <Button
              size="sm"
              variant="ghost"
              aria-label="Previous step"
              disabled={at === 0}
              onClick={() => {
                setIndex(at - 1);
              }}
            >
              <SkipBack aria-hidden="true" />
            </Button>
            <Button
              size="sm"
              aria-label={playing ? "Pause" : "Play"}
              disabled={buckets.length === 0}
              onClick={() => {
                if (playing) {
                  setPlaying(false);
                  return;
                }
                if (at >= buckets.length - 1) setIndex(0);
                setPlaying(true);
              }}
            >
              {playing ? <Pause aria-hidden="true" /> : <Play aria-hidden="true" />}
              {playing ? "Pause" : "Play"}
            </Button>
            <Button
              size="sm"
              variant="ghost"
              aria-label="Next step"
              disabled={at >= buckets.length - 1}
              onClick={() => {
                setIndex(at + 1);
              }}
            >
              <SkipForward aria-hidden="true" />
            </Button>
          </CardActions>
        </CardHeader>
        <CardContent className="flex flex-col gap-3">
          {timeline.isError ? (
            <ErrorState
              title="Could not load the timeline"
              description="The API may be unavailable."
            />
          ) : timeline.isPending ? (
            <Skeleton className="h-32 w-full" />
          ) : (
            <>
              <DensityChart
                buckets={buckets}
                categoryOrder={categoryOrder}
                index={at}
                onSeek={(i) => {
                  setIndex(i);
                  setPlaying(false);
                }}
                categoryName={categoryName}
              />
              <label className="flex flex-col gap-1 text-sm">
                <span className="type-small text-foreground-subtle">Position</span>
                <input
                  type="range"
                  min={0}
                  max={Math.max(buckets.length - 1, 0)}
                  value={at}
                  aria-valuetext={bucket ? formatDateTime(bucket.start) : undefined}
                  onChange={(e) => {
                    setIndex(Number(e.target.value));
                    setPlaying(false);
                  }}
                  className="w-full accent-accent"
                />
              </label>
              {bucket ? (
                <p className="text-sm text-foreground" aria-live="polite">
                  <span className="font-medium">
                    {formatDateTime(bucket.start)} to {formatDateTime(bucket.end)}
                  </span>
                  {" · "}
                  {formatInteger(bucket.total)} events
                  {bucket.coverage !== "covered" ? (
                    <Badge tone="warning" className="ml-2">
                      {COVERAGE_LABEL[bucket.coverage]}
                    </Badge>
                  ) : null}
                </p>
              ) : null}
              <DataNotes timeline={timeline.data} />
            </>
          )}
        </CardContent>
      </Card>

      <div className="grid gap-4 xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <Card className="flex min-h-112 flex-col overflow-hidden">
          <CardHeader>
            <CardHeading>
              <CardTitle>Map</CardTitle>
              <CardDescription>
                {state.trail === "cumulative"
                  ? "Events from the start of the period up to this step."
                  : "Events in this step."}{" "}
                {points.data
                  ? `${formatInteger(drawable.length)} with a usable point${points.data.truncated ? ` (newest ${formatInteger(drawable.length)} of ${formatInteger(points.data.total)})` : ""}.`
                  : ""}
              </CardDescription>
            </CardHeading>
          </CardHeader>
          <div className="relative flex min-h-96 flex-1">
            <GlobePanel
              points={drawable}
              selectedId={selected}
              onSelect={setSelected}
              categoryName={categoryName}
              flyTo={null}
              at={bucket ? Date.parse(bucket.end) : undefined}
              fallback={
                <EmptyState
                  kind="unavailable"
                  title="The 3D globe needs WebGL"
                  description="The list beside it shows the events in this step."
                />
              }
            />
          </div>
        </Card>
        <Card>
          <CardHeader>
            <CardHeading>
              <CardTitle>Events in this step</CardTitle>
              <CardDescription>
                Oldest first. Occurrence time is when it happened; published is when the source
                reported it.
              </CardDescription>
            </CardHeading>
          </CardHeader>
          <CardContent>
            {events.isError ? (
              <ErrorState density="compact" title="Could not load the events" />
            ) : events.isPending ? (
              <Skeleton className="h-40 w-full" />
            ) : events.data.items.length === 0 ? (
              <EmptyState
                density="compact"
                title="No recorded events in this step"
                description={
                  bucket && bucket.coverage !== "covered"
                    ? "No source was fully polled for this period, so events may be missing rather than absent."
                    : "Sources were polled for this period and reported nothing matching the filters."
                }
              />
            ) : (
              <ul
                className="flex flex-col divide-y divide-border-subtle"
                aria-label="Events in this step"
              >
                {events.data.items.map((e) => (
                  <li key={e.id} className="flex flex-col gap-1 py-2 text-sm">
                    <button
                      type="button"
                      className="text-left font-medium text-accent hover:underline focus-visible:focus-ring"
                      onClick={() => {
                        setSelected(e.id);
                      }}
                    >
                      {e.title}
                    </button>
                    <div className="flex flex-wrap items-center gap-x-3 gap-y-1 type-small text-foreground-muted">
                      <CategoryBadge slug={e.category.slug} name={e.category.name} />
                      <span>Occurred {formatDateTime(e.occurred_at)}</span>
                      <span>
                        {e.published_at
                          ? `Published ${formatDateTime(e.published_at)}`
                          : "No publication time from the source"}
                      </span>
                      {e.country ? <span>{e.country.name}</span> : null}
                      <Link
                        to={`/impact-graph?node=event:${e.id}`}
                        className="inline-flex items-center gap-1 text-accent hover:underline focus-visible:focus-ring"
                      >
                        <Share2 aria-hidden="true" className="size-3" />
                        Relationships
                      </Link>
                    </div>
                  </li>
                ))}
                {events.data.page.next_cursor ? (
                  <li className="py-2 type-small text-foreground-subtle">
                    Showing the first {events.data.items.length}. Export CSV for all of them.
                  </li>
                ) : null}
              </ul>
            )}
          </CardContent>
        </Card>
      </div>

      <CompareCard
        filters={filters}
        period={{ start: state.start, end: state.end }}
        other={other}
        onOtherChange={setOther}
        categoryName={categoryName}
      />

      <EventDetailDrawer
        eventId={selected}
        onClose={() => {
          setSelected(null);
        }}
        actions={
          selected ? (
            <Button size="sm" variant="secondary" asChild>
              <Link to={`/impact-graph?node=event:${selected}`}>Explore relationships</Link>
            </Button>
          ) : null
        }
      />
    </PageContainer>
  );
}

function stepLabel(seconds: number): string {
  if (seconds % 86400 === 0) {
    const days = seconds / 86400;
    return days === 1 ? "1 day" : `${String(days)} days`;
  }
  const hours = seconds / 3600;
  return hours === 1 ? "1 hour" : `${String(hours)} hours`;
}

function DataNotes({ timeline }: { timeline: ReturnType<typeof useTimeline>["data"] }) {
  if (!timeline) return null;
  const gaps = timeline.buckets.filter((b) => b.coverage === "not_covered").length;
  const unknown = timeline.buckets.some((b) => b.coverage === "unknown");
  return (
    <ul className="flex flex-col gap-0.5 type-small text-foreground-muted">
      <li>
        {timeline.earliest_event_at
          ? `Recorded events matching these filters run from ${formatDateTime(timeline.earliest_event_at)} to ${formatDateTime(timeline.latest_event_at ?? timeline.earliest_event_at)}.`
          : "No recorded events match these filters at any time."}
      </li>
      {gaps > 0 ? (
        <li>
          {gaps} of {timeline.buckets.length} steps had no source polled for them: empty steps there
          mean no data, not no events.
        </li>
      ) : null}
      {unknown ? <li>Some sources do not record which period they were polled for.</li> : null}
      {timeline.sources.length > 0 ? (
        <li>
          Polled sources:{" "}
          {timeline.sources
            .map((s) => `${s.name} (${pollSummary(s.windows.length, s.windowless)})`)
            .join(", ")}
          .
        </li>
      ) : (
        <li>No source ingestion runs cover this period.</li>
      )}
    </ul>
  );
}

function Controls({
  state,
  update,
  categories,
}: {
  state: ReplayParams;
  update: (next: Partial<ReplayParams>) => void;
  categories: { slug: string; name: string }[];
}) {
  const countries = useCountries();
  const startId = useId();
  const endId = useId();
  const countryId = useId();
  const speedId = useId();
  const trailId = useId();
  return (
    <Card>
      <CardContent className="flex flex-col gap-3 pt-4">
        <div className="flex flex-wrap items-end gap-3">
          <div className="flex flex-col gap-0.5">
            <label htmlFor={startId} className="type-small text-foreground-subtle">
              From (UTC)
            </label>
            <input
              id={startId}
              type="datetime-local"
              value={toInputValue(state.start)}
              onChange={(e) => {
                const start = fromInputValue(e.target.value);
                if (start && Date.parse(start) < Date.parse(state.end)) update({ start });
              }}
              className={field}
            />
          </div>
          <div className="flex flex-col gap-0.5">
            <label htmlFor={endId} className="type-small text-foreground-subtle">
              To (UTC)
            </label>
            <input
              id={endId}
              type="datetime-local"
              value={toInputValue(state.end)}
              onChange={(e) => {
                const end = fromInputValue(e.target.value);
                if (end && Date.parse(end) > Date.parse(state.start)) update({ end });
              }}
              className={field}
            />
          </div>
          <div className="flex flex-col gap-0.5">
            <label htmlFor={countryId} className="type-small text-foreground-subtle">
              Country
            </label>
            <select
              id={countryId}
              value={state.country ?? ""}
              onChange={(e) => {
                update({ country: e.target.value || null });
              }}
              className={field}
            >
              <option value="">All countries</option>
              {(countries.data ?? []).map((c) => (
                <option key={c.code} value={c.code}>
                  {c.name}
                </option>
              ))}
            </select>
          </div>
          <div className="flex flex-col gap-0.5">
            <label htmlFor={speedId} className="type-small text-foreground-subtle">
              Speed
            </label>
            <select
              id={speedId}
              value={state.speed}
              onChange={(e) => {
                update({ speed: Number(e.target.value) as Speed });
              }}
              className={field}
            >
              {SPEEDS.map((s) => (
                <option key={s} value={s}>
                  {s}× ({stepDelayLabel(s)})
                </option>
              ))}
            </select>
          </div>
          <div className="flex flex-col gap-0.5">
            <label htmlFor={trailId} className="type-small text-foreground-subtle">
              Map shows
            </label>
            <select
              id={trailId}
              value={state.trail}
              onChange={(e) => {
                update({ trail: e.target.value === "cumulative" ? "cumulative" : "step" });
              }}
              className={field}
            >
              <option value="step">This step only</option>
              <option value="cumulative">Everything up to this step</option>
            </select>
          </div>
        </div>
        <fieldset className="flex flex-wrap items-center gap-2">
          <legend className="sr-only">Categories</legend>
          <span className="type-small text-foreground-subtle">Categories:</span>
          {categories.map((c) => {
            const on = state.categories.includes(c.slug);
            return (
              <Button
                key={c.slug}
                size="xs"
                variant={on ? "secondary" : "ghost"}
                aria-pressed={on}
                onClick={() => {
                  update({
                    categories: on
                      ? state.categories.filter((x) => x !== c.slug)
                      : [...state.categories, c.slug],
                  });
                }}
              >
                {c.name}
              </Button>
            );
          })}
          {state.categories.length > 0 ? (
            <Button
              size="xs"
              variant="ghost"
              onClick={() => {
                update({ categories: [] });
              }}
            >
              All categories
            </Button>
          ) : null}
        </fieldset>
      </CardContent>
    </Card>
  );
}

function stepDelayLabel(speed: Speed): string {
  const ms = stepDelay(speed);
  return ms >= 1000 ? "1 step a second" : `${String(speed)} steps a second`;
}

function pollSummary(windows: number, windowless: boolean): string {
  const recorded =
    windows === 0
      ? "no recorded polling window"
      : `${String(windows)} polling window${windows === 1 ? "" : "s"}`;
  return windowless ? `${recorded}, plus runs with no recorded window` : recorded;
}
