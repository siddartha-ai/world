import {
  Activity,
  CloudLightning,
  Globe as GlobeIcon,
  List,
  Newspaper,
  RefreshCw,
} from "lucide-react";
import { useQueryClient } from "@tanstack/react-query";
import { useMemo, type ReactNode } from "react";
import { Link } from "react-router";
import { Button } from "@/components/ui/button";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { Spinner } from "@/components/ui/spinner";
import {
  categoryDotClass,
  eventKeys,
  feedFetchSize,
  EventDetailDrawer,
  EventFeed,
  formatNativeSeverity,
  useCategories,
  useEventPoints,
  useEventStats,
  useLatestEvents,
  type EventFilterParams,
  type EventSource,
} from "@/features/events";
import { rangeEnd, rangeStart, timeRange, useGlobalFilters } from "@/features/shell";
import { ApiError } from "@/lib/api";
import { formatDateTime, formatInteger, formatTime } from "@/lib/format";
import { cn } from "@/lib/utils";
import { BriefingsPanel } from "./briefings-panel";
import { CategoriesPanel } from "./categories-panel";
import { CategoryFilter } from "./category-filter";
import { EventListView } from "./event-list-view";
import { GlobePanel } from "./globe-panel";
import { toEventPoints } from "./markers";
import { toggle } from "./overview-state";
import { PluginLayersPanel } from "./plugin-layers-panel";
import { RegionSelect } from "./region-select";
import { bboxParam, regionById } from "./regions";
import { SourcesPanel } from "./sources-panel";
import { StatTiles } from "./stat-tiles";
import { Timeline } from "./timeline";
import { useOverviewState } from "./use-overview-state";
import { WatchlistsPanel } from "./watchlists-panel";

const LATEST_ROWS = 8;

/**
 * The Global Overview: headline counts, the event globe with a timeline,
 * category and watchlist rails, and live feeds. Each region loads on its own
 * so a failing query or provider never blanks the whole page.
 */
export function OverviewPage() {
  const { range, country } = useGlobalFilters();
  const queryClient = useQueryClient();
  const [state, update] = useOverviewState();
  const region = regionById(state.region);
  const categories = useCategories();

  const rangeFrom = rangeStart(range).toISOString();
  const base = useMemo<EventFilterParams>(
    () => ({
      categories: state.categories,
      severities: state.severities,
      countries: country ? [country] : [],
      bbox: bboxParam(region),
    }),
    [state.categories, state.severities, country, region],
  );
  // The whole range, for the timeline; the picked slice (if any) for everything else.
  const rangeFilters = useMemo(() => ({ ...base, start: rangeFrom }), [base, rangeFrom]);
  const filters = useMemo<EventFilterParams>(
    () =>
      state.window ? { ...base, start: state.window.start, end: state.window.end } : rangeFilters,
    [base, state.window, rangeFilters],
  );
  const timelineStats = useEventStats(rangeFilters);
  const stats = useEventStats(filters);
  // Only what has happened: forecasts have the weather feed, and would fill this one.
  const latest = useLatestEvents(
    { ...filters, end: filters.end ?? rangeEnd().toISOString() },
    feedFetchSize(LATEST_ROWS),
  );
  const quakes = useLatestEvents({ ...filters, categories: ["earthquake"] }, 5);
  const weather = useLatestEvents({ ...filters, categories: ["weather"] }, 5);
  const query = useEventPoints(filters);
  const points = useMemo(() => toEventPoints(query.data?.features ?? []), [query.data]);

  const names = useMemo(
    () => new Map((categories.data ?? []).map((c) => [c.slug, c.name])),
    [categories.data],
  );
  const categoryName = (slug: string) => names.get(slug) ?? slug;
  const counts = useMemo(
    () => (stats.data ? new Map(stats.data.by_category.map((c) => [c.slug, c.count])) : undefined),
    [stats.data],
  );

  const filtered =
    state.categories.length > 0 ||
    state.severities.length > 0 ||
    state.window !== null ||
    country !== null ||
    region.bbox !== null;
  const rangeLabel = timeRange(range).label.toLowerCase();
  const windowLabel = state.window
    ? `${formatDateTime(state.window.start)} to ${formatTime(state.window.end)}`
    : `in the ${rangeLabel}`;
  const select = (id: string) => {
    update({ event: id });
  };

  const empty = (
    <EmptyState
      kind={filtered ? "no-results" : "empty"}
      title={filtered ? "No events match these filters" : `No events in the ${rangeLabel}`}
      description={
        filtered ? (
          "Try more categories, a wider region or a longer time range."
        ) : (
          <>
            Nothing has been ingested for this period. Data providers are off until enabled; see{" "}
            <Link to="/developers" className="text-accent underline-offset-2 hover:underline">
              Developer Platform
            </Link>{" "}
            for their status.
          </>
        )
      }
      action={
        filtered ? (
          <Button
            size="sm"
            variant="outline"
            onClick={() => {
              update({ categories: [], severities: [], region: "world", window: null });
            }}
          >
            Clear filters
          </Button>
        ) : undefined
      }
    />
  );
  const error = query.isError ? (
    <ErrorState
      title="Events could not be loaded"
      description={query.data ? "Showing the last events received." : undefined}
      reference={query.error instanceof ApiError ? query.error.requestId : undefined}
      action={
        <Button size="sm" variant="outline" onClick={() => void query.refetch()}>
          Retry
        </Button>
      }
    />
  ) : undefined;

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="flex shrink-0 flex-wrap items-center gap-2 border-b border-border-subtle bg-surface-1 px-3 py-2">
        <h1 className="mr-auto type-title text-foreground md:mr-1 xl:mr-auto">Global Overview</h1>
        <div className="order-last min-w-0 basis-full overflow-x-auto md:order-none md:flex-1 xl:hidden">
          <CategoryFilter
            selected={state.categories}
            counts={counts}
            onToggle={(slug) => {
              update({ categories: toggle(state.categories, slug) });
            }}
            onClear={() => {
              update({ categories: [] });
            }}
          />
        </div>
        <RegionSelect
          value={state.region}
          onChange={(id) => {
            update({ region: id });
          }}
        />
        <ViewToggle
          view={state.view}
          onChange={(view) => {
            update({ view }, { replace: true });
          }}
        />
      </div>

      <div className="flex min-h-0 flex-1 flex-col overflow-y-auto xl:flex-row xl:overflow-hidden">
        <aside
          aria-label="Categories and watchlists"
          className="order-last flex shrink-0 flex-col gap-4 border-t border-border-subtle bg-surface-1 p-3 xl:order-none xl:w-60 xl:overflow-y-auto xl:border-t-0 xl:border-r"
        >
          <div className="hidden xl:block">
            <CategoriesPanel
              selected={state.categories}
              counts={counts}
              onToggle={(slug) => {
                update({ categories: toggle(state.categories, slug) });
              }}
              onClear={() => {
                update({ categories: [] });
              }}
            />
          </div>
          <PluginLayersPanel
            categories={state.categories}
            severities={state.severities}
            onApply={(filters) => {
              update(filters);
            }}
            onClear={() => {
              update({ categories: [], severities: [] });
            }}
          />
          <WatchlistsPanel />
        </aside>

        <div className="flex min-w-0 shrink-0 flex-col xl:min-h-0 xl:flex-1 xl:shrink">
          <StatTiles
            stats={stats.data}
            loading={stats.isPending}
            failed={stats.isError}
            windowLabel={windowLabel}
          />
          <div className="relative flex h-112 flex-col md:h-136 xl:h-auto xl:min-h-0 xl:flex-1">
            {state.view === "globe" ? (
              <GlobePanel
                points={points}
                selectedId={state.event}
                onSelect={select}
                categoryName={categoryName}
                flyTo={{
                  ...region.view,
                  key: region.id,
                  keepRotating: region.bbox === null,
                }}
                fallback={
                  <EmptyState
                    kind="unavailable"
                    title="The 3D globe needs WebGL"
                    description="This browser or device has WebGL turned off. The list view shows the same events."
                    action={
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => {
                          update({ view: "list" }, { replace: true });
                        }}
                      >
                        Show list
                      </Button>
                    }
                  />
                }
                overlay={
                  <GlobeOverlay>
                    {query.isPending ? (
                      <span
                        className="flex items-center gap-2 px-3 py-2 type-small text-foreground-muted"
                        role="status"
                      >
                        <Spinner size={14} /> Loading events…
                      </span>
                    ) : error ? (
                      error
                    ) : points.length === 0 ? (
                      empty
                    ) : null}
                  </GlobeOverlay>
                }
              />
            ) : (
              <div className="min-h-0 flex-1 overflow-y-auto">
                <EventListView
                  points={points}
                  categoryName={categoryName}
                  selectedId={state.event}
                  onSelect={select}
                  loading={query.isPending}
                  error={query.data ? undefined : error}
                  emptyState={empty}
                />
              </div>
            )}
          </div>
          <Timeline
            timeline={timelineStats.data?.timeline}
            loading={timelineStats.isPending}
            failed={timelineStats.isError}
            selected={state.window}
            onSelect={(window) => {
              update({ window });
            }}
          />
        </div>

        <aside
          aria-label="Live feeds"
          className="flex shrink-0 flex-col gap-3 border-t border-border-subtle bg-surface-1 p-3 md:grid md:grid-cols-2 xl:flex xl:w-80 xl:overflow-y-auto xl:border-t-0 xl:border-l"
        >
          <EventFeed
            title="Latest events"
            icon={Newspaper}
            page={latest.data}
            rows={LATEST_ROWS}
            loading={latest.isPending}
            error={latest.error}
            onRetry={() => void latest.refetch()}
            onSelect={select}
            selectedId={state.event}
            emptyTitle={`No events ${windowLabel}`}
          />
          <EventFeed
            title="Earthquake updates"
            icon={Activity}
            page={quakes.data}
            loading={quakes.isPending}
            error={quakes.error}
            onRetry={() => void quakes.refetch()}
            onSelect={select}
            selectedId={state.event}
            emptyTitle="No earthquakes recorded"
            emptyDescription="Earthquakes appear here when an earthquake source is enabled and reports one."
            detail={(item) =>
              item.severity.native !== null ? (
                <span className="type-data text-foreground-muted">
                  {formatNativeSeverity(item.severity)}
                </span>
              ) : null
            }
          />
          <EventFeed
            title="Weather highlights"
            icon={CloudLightning}
            page={weather.data}
            loading={weather.isPending}
            error={weather.error}
            onRetry={() => void weather.refetch()}
            onSelect={select}
            selectedId={state.event}
            emptyTitle="No notable weather"
            emptyDescription="Heavy or violent weather appears here when a weather source is enabled and reports it."
          />
          <BriefingsPanel filters={filters} selectedId={state.event} onSelect={select} />
          <SourcesPanel bySource={stats.data?.by_source} />
        </aside>
      </div>

      <StatusBar
        shown={points.length}
        total={query.data?.total}
        truncated={query.data?.truncated ?? false}
        updatedAt={query.dataUpdatedAt}
        fetching={query.isFetching}
        sources={query.data?.sources ?? []}
        categories={[...new Set(points.map((p) => p.category))].sort()}
        categoryName={categoryName}
        onRefresh={() => void queryClient.invalidateQueries({ queryKey: eventKeys.all })}
      />

      <EventDetailDrawer
        eventId={state.event}
        dim={state.view !== "globe"}
        actions={
          state.event ? (
            <Button asChild size="sm" variant="outline">
              <Link to={`/events/${state.event}`}>Open full page</Link>
            </Button>
          ) : undefined
        }
        onClose={() => {
          update({ event: null });
        }}
      />
    </div>
  );
}

function GlobeOverlay({ children }: { children: ReactNode }) {
  if (!children) return null;
  return (
    <div className="pointer-events-none absolute inset-x-0 top-4 flex justify-center px-4">
      <div className="pointer-events-auto max-w-md rounded-md border border-border bg-overlay shadow-popover">
        {children}
      </div>
    </div>
  );
}

function ViewToggle({
  view,
  onChange,
}: {
  view: "globe" | "list";
  onChange: (view: "globe" | "list") => void;
}) {
  return (
    <div role="group" aria-label="View" className="flex rounded-md border border-border p-0.5">
      {(
        [
          ["globe", "Globe", GlobeIcon],
          ["list", "List", List],
        ] as const
      ).map(([id, label, Icon]) => (
        <Button
          key={id}
          size="xs"
          variant={view === id ? "secondary" : "ghost"}
          aria-pressed={view === id}
          onClick={() => {
            onChange(id);
          }}
          className="border-0"
        >
          <Icon aria-hidden="true" />
          {label}
        </Button>
      ))}
    </div>
  );
}

function StatusBar({
  shown,
  total,
  truncated,
  updatedAt,
  fetching,
  sources,
  categories,
  categoryName,
  onRefresh,
}: {
  shown: number;
  total: number | undefined;
  truncated: boolean;
  updatedAt: number;
  fetching: boolean;
  sources: readonly EventSource[];
  categories: readonly string[];
  categoryName: (slug: string) => string;
  onRefresh: () => void;
}) {
  return (
    <footer className="flex shrink-0 flex-wrap items-center gap-x-4 gap-y-1 border-t border-border-subtle bg-surface-1 px-3 py-1.5 type-small text-foreground-subtle">
      <span aria-live="polite">
        {total === undefined
          ? "—"
          : truncated
            ? `Showing the newest ${formatInteger(shown)} of ${formatInteger(total)} events`
            : `${formatInteger(shown)} events`}
      </span>
      {categories.length > 0 ? (
        <ul aria-label="Legend" className="flex flex-wrap items-center gap-x-3 gap-y-0.5">
          {categories.map((slug) => (
            <li key={slug} className="flex items-center gap-1">
              <span
                aria-hidden="true"
                className={cn("size-2 rounded-xs", categoryDotClass(slug))}
              />
              {categoryName(slug)}
            </li>
          ))}
        </ul>
      ) : null}
      <span className="ml-auto flex items-center gap-1">
        {sources.length > 0 ? (
          <span>
            Sources:{" "}
            {sources.map((s, i) => (
              <span key={s.slug}>
                {i > 0 ? "; " : ""}
                <span title={s.attribution}>{s.name}</span> ({s.license})
              </span>
            ))}
          </span>
        ) : null}
        {updatedAt > 0 ? <span>· Updated {formatTime(updatedAt)}</span> : null}
        <Button
          size="icon-xs"
          variant="ghost"
          aria-label="Refresh events"
          onClick={onRefresh}
          loading={fetching}
        >
          {fetching ? null : <RefreshCw aria-hidden="true" />}
        </Button>
      </span>
    </footer>
  );
}
