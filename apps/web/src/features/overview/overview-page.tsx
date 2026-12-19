import { Globe as GlobeIcon, List, RefreshCw } from "lucide-react";
import { useMemo, type ReactNode } from "react";
import { Link } from "react-router";
import { Button } from "@/components/ui/button";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { Spinner } from "@/components/ui/spinner";
import {
  categoryDotClass,
  EventDetailDrawer,
  useCategories,
  useEventPoints,
  type EventFilterParams,
  type EventSource,
} from "@/features/events";
import { rangeStart, timeRange, useGlobalFilters } from "@/features/shell";
import { ApiError } from "@/lib/api";
import { formatInteger, formatTime } from "@/lib/format";
import { cn } from "@/lib/utils";
import { CategoryFilter } from "./category-filter";
import { EventListView } from "./event-list-view";
import { GlobePanel } from "./globe-panel";
import { toEventPoints } from "./markers";
import { toggle } from "./overview-state";
import { RegionSelect } from "./region-select";
import { bboxParam, regionById } from "./regions";
import { useOverviewState } from "./use-overview-state";

/** The Global Overview: the event globe with category, region and time filters. */
export function OverviewPage() {
  const { range, country } = useGlobalFilters();
  const [state, update] = useOverviewState();
  const region = regionById(state.region);
  const categories = useCategories();

  const filters = useMemo<EventFilterParams>(
    () => ({
      categories: state.categories,
      severities: state.severities,
      countries: country ? [country] : [],
      start: rangeStart(range).toISOString(),
      bbox: bboxParam(region),
    }),
    [state.categories, state.severities, country, range, region],
  );
  const query = useEventPoints(filters);
  const points = useMemo(() => toEventPoints(query.data?.features ?? []), [query.data]);

  const names = useMemo(
    () => new Map((categories.data ?? []).map((c) => [c.slug, c.name])),
    [categories.data],
  );
  const categoryName = (slug: string) => names.get(slug) ?? slug;
  const counts = useMemo(() => {
    if (!query.data || query.data.truncated) return undefined;
    const map = new Map<string, number>();
    for (const p of points) map.set(p.category, (map.get(p.category) ?? 0) + 1);
    return map;
  }, [points, query.data]);

  const filtered =
    state.categories.length > 0 ||
    state.severities.length > 0 ||
    country !== null ||
    region.bbox !== null;
  const rangeLabel = timeRange(range).label.toLowerCase();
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
              update({ categories: [], severities: [], region: "world" });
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
        <h1 className="mr-auto type-title text-foreground md:mr-1">Global Overview</h1>
        <div className="order-last min-w-0 basis-full overflow-x-auto md:order-none md:flex-1">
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

      {state.view === "globe" ? (
        <GlobePanel
          points={points}
          selectedId={state.event}
          onSelect={select}
          categoryName={categoryName}
          flyTo={{ ...region.view, key: region.id }}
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

      <StatusBar
        shown={points.length}
        total={query.data?.total}
        truncated={query.data?.truncated ?? false}
        updatedAt={query.dataUpdatedAt}
        fetching={query.isFetching}
        sources={query.data?.sources ?? []}
        categories={[...new Set(points.map((p) => p.category))].sort()}
        categoryName={categoryName}
        onRefresh={() => void query.refetch()}
      />

      <EventDetailDrawer
        eventId={state.event}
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
          <li>Marker height shows severity</li>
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
