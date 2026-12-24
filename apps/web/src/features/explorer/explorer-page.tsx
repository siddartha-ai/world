import { Search, X } from "lucide-react";
import { useId, useMemo, useState, type ReactNode, type SyntheticEvent } from "react";
import { Link } from "react-router";
import { Button } from "@/components/ui/button";
import { DataTable, type DataTableColumn } from "@/components/ui/data-table";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { SeverityBadge } from "@/components/severity";
import {
  CategoryBadge,
  eventHeadline,
  formatOccurred,
  useCategories,
  useEventSearch,
  useEventSources,
  type EventSummary,
} from "@/features/events";
import {
  PageContainer,
  PageHeader,
  rangeEnd,
  rangeStart,
  timeRange,
  useGlobalFilters,
} from "@/features/shell";
import { ApiError } from "@/lib/api";
import { formatInteger } from "@/lib/format";
import { SEVERITY_LABELS, SEVERITY_LEVELS } from "@/lib/severity";
import { cn } from "@/lib/utils";
import { hasFilters, includesUpcoming, toEventFilters } from "./explorer-state";
import { useExplorerState } from "./use-explorer-state";

const fieldClass =
  "h-8 rounded-md border border-border bg-surface-1 px-2 text-sm text-foreground hover:border-border-strong focus-visible:focus-ring";

/** Live Intelligence: search and filter every stored event; filtering happens in the API. */
export function ExplorerPage() {
  const { range, country } = useGlobalFilters();
  const [state, update] = useExplorerState();
  const categories = useCategories();
  const sources = useEventSources();
  const rangeFrom = rangeStart(range).toISOString();
  const rangeTo = rangeEnd().toISOString();
  const filters = useMemo(
    () => toEventFilters(state, country, rangeFrom, rangeTo),
    [state, country, rangeFrom, rangeTo],
  );
  const search = useEventSearch(filters, state.sort);
  const rows = useMemo(() => search.data?.pages.flatMap((p) => p.items) ?? [], [search.data]);

  const categoryName = useMemo(() => {
    const names = new Map<string, string>();
    for (const c of categories.data ?? []) {
      names.set(c.slug, c.name);
      for (const s of c.subcategories) names.set(s.slug, s.name);
    }
    return (slug: string) => names.get(slug) ?? slug;
  }, [categories.data]);
  const sourceName = (slug: string) => sources.data?.find((s) => s.slug === slug)?.name ?? slug;

  const columns: DataTableColumn<EventSummary>[] = [
    {
      id: "time",
      header: "Occurred",
      cell: (e) => <span className="type-data">{formatOccurred(e)}</span>,
      sortValue: (e) => e.occurred_at,
      width: "11rem",
    },
    {
      id: "title",
      header: "Event",
      cell: (e) => (
        <span className="flex flex-col gap-0.5">
          <Link
            to={`/events/${e.id}`}
            className="line-clamp-2 break-words text-foreground hover:text-accent hover:underline focus-visible:focus-ring"
          >
            {eventHeadline(e)}
          </Link>
          {e.article || e.description ? (
            <span className="line-clamp-1 type-small text-foreground-subtle">
              {e.article ? e.title : e.description}
            </span>
          ) : null}
        </span>
      ),
      width: "45%",
    },
    {
      id: "category",
      header: "Category",
      cell: (e) => <CategoryBadge slug={e.category.slug} name={e.category.name} />,
      hideBelow: "md",
    },
    {
      id: "severity",
      header: "Severity",
      cell: (e) => <SeverityBadge level={e.severity.level} compact />,
    },
    {
      id: "place",
      header: "Where",
      cell: (e) => (
        <span className="flex flex-col">
          <span className="line-clamp-2">{e.location?.place_name ?? e.country?.name ?? "—"}</span>
          {e.country ? (
            <span className="type-small text-foreground-subtle">{e.country.code}</span>
          ) : null}
        </span>
      ),
      hideBelow: "lg",
    },
    {
      id: "source",
      header: "Source",
      cell: (e) => <span className="type-small">{e.source?.name ?? "—"}</span>,
      hideBelow: "lg",
    },
  ];

  const filtered = hasFilters(state) || country !== null;
  const rangeLabel =
    state.from || state.to
      ? `${state.from ?? "the beginning"} to ${state.to ?? "now"}`
      : timeRange(range).label.toLowerCase();
  const clearAll = () => {
    update({ q: "", categories: [], severities: [], sources: [], from: null, to: null });
  };

  return (
    <PageContainer>
      <PageHeader
        title="Live Intelligence"
        description="Search and filter every stored event. Results come straight from the database, newest first unless you choose otherwise."
      />
      <div className="flex flex-col gap-3">
        <SearchBox
          value={state.q}
          onSubmit={(q) => {
            update({ q });
          }}
        />
        <div
          role="group"
          aria-label="Filters"
          className="flex flex-wrap items-end gap-3 rounded-md border border-border-subtle bg-surface-1 p-3"
        >
          <Field label="Category">
            {(id) => (
              <select
                id={id}
                value=""
                className={fieldClass}
                onChange={(e) => {
                  if (e.target.value && !state.categories.includes(e.target.value))
                    update({ categories: [...state.categories, e.target.value] });
                }}
              >
                <option value="">Add a category…</option>
                {(categories.data ?? []).map((c) => (
                  <optgroup key={c.slug} label={c.name}>
                    <option value={c.slug}>All {c.name.toLowerCase()}</option>
                    {c.subcategories.map((s) => (
                      <option key={s.slug} value={s.slug}>
                        {s.name}
                      </option>
                    ))}
                  </optgroup>
                ))}
              </select>
            )}
          </Field>
          <Field label="Source">
            {(id) => (
              <select
                id={id}
                value=""
                className={fieldClass}
                disabled={!sources.data?.length}
                onChange={(e) => {
                  if (e.target.value && !state.sources.includes(e.target.value))
                    update({ sources: [...state.sources, e.target.value] });
                }}
              >
                <option value="">
                  {sources.data?.length === 0 ? "No sources yet" : "Add a source…"}
                </option>
                {(sources.data ?? []).map((s) => (
                  <option key={s.slug} value={s.slug}>
                    {s.name}
                  </option>
                ))}
              </select>
            )}
          </Field>
          <Field label="From (UTC)">
            {(id) => (
              <input
                id={id}
                type="date"
                value={state.from ?? ""}
                max={state.to ?? undefined}
                className={fieldClass}
                onChange={(e) => {
                  update({ from: e.target.value || null });
                }}
              />
            )}
          </Field>
          <Field label="To (UTC)">
            {(id) => (
              <input
                id={id}
                type="date"
                value={state.to ?? ""}
                min={state.from ?? undefined}
                className={fieldClass}
                onChange={(e) => {
                  update({ to: e.target.value || null });
                }}
              />
            )}
          </Field>
          <Field label="Sort">
            {(id) => (
              <select
                id={id}
                value={state.sort}
                className={fieldClass}
                onChange={(e) => {
                  update({ sort: e.target.value === "oldest" ? "oldest" : "newest" });
                }}
              >
                <option value="newest">Newest first</option>
                <option value="oldest">Oldest first</option>
              </select>
            )}
          </Field>
          <fieldset className="flex flex-col gap-1">
            <legend className="type-small text-foreground-muted">Severity</legend>
            <div className="flex flex-wrap gap-1">
              {SEVERITY_LEVELS.map((level) => {
                const pressed = state.severities.includes(level);
                return (
                  <Button
                    key={level}
                    size="sm"
                    variant={pressed ? "secondary" : "ghost"}
                    aria-pressed={pressed}
                    onClick={() => {
                      update({
                        severities: pressed
                          ? state.severities.filter((s) => s !== level)
                          : [...state.severities, level],
                      });
                    }}
                  >
                    {SEVERITY_LABELS[level]}
                  </Button>
                );
              })}
            </div>
          </fieldset>
          <Button
            size="sm"
            variant={includesUpcoming(state) ? "secondary" : "ghost"}
            aria-pressed={includesUpcoming(state)}
            disabled={includesUpcoming(state) && !state.upcoming}
            title="Forecasts and warnings that have not started yet. A search or dates include them anyway."
            onClick={() => {
              update({ upcoming: !state.upcoming });
            }}
          >
            Include upcoming
          </Button>
        </div>

        <ActiveFilters
          chips={[
            ...(state.q
              ? [
                  {
                    key: "q",
                    label: `“${state.q}”`,
                    remove: () => {
                      update({ q: "" });
                    },
                  },
                ]
              : []),
            ...state.categories.map((slug) => ({
              key: `cat:${slug}`,
              label: categoryName(slug),
              remove: () => {
                update({ categories: state.categories.filter((c) => c !== slug) });
              },
            })),
            ...state.sources.map((slug) => ({
              key: `src:${slug}`,
              label: sourceName(slug),
              remove: () => {
                update({ sources: state.sources.filter((s) => s !== slug) });
              },
            })),
          ]}
          onClear={hasFilters(state) ? clearAll : undefined}
        />

        <p className="type-small text-foreground-muted" aria-live="polite">
          {search.data
            ? `${formatInteger(rows.length)} ${rows.length === 1 ? "event" : "events"} loaded · ${rangeLabel}${country ? ` · country ${country}` : ""}${search.hasNextPage ? " · more available" : ""}`
            : " "}
        </p>

        <DataTable
          caption="Events"
          columns={columns}
          rows={rows}
          getRowId={(e) => e.id}
          loading={search.isPending}
          manualSort
          sort={{ columnId: "time", direction: state.sort === "newest" ? "desc" : "asc" }}
          onSortChange={(sort) => {
            update({ sort: sort?.direction === "asc" ? "oldest" : "newest" });
          }}
          error={
            search.isError && !search.data ? (
              <ErrorState
                title="Events could not be loaded"
                reference={search.error instanceof ApiError ? search.error.requestId : undefined}
                action={
                  <Button size="sm" variant="outline" onClick={() => void search.refetch()}>
                    Retry
                  </Button>
                }
              />
            ) : undefined
          }
          emptyState={
            <EmptyState
              kind={filtered ? "no-results" : "empty"}
              title={filtered ? "No events match" : "No events stored for this period"}
              description={
                filtered
                  ? "Try other words, fewer filters or a longer time range."
                  : "Nothing has been ingested yet; data providers are off until enabled."
              }
              action={
                hasFilters(state) ? (
                  <Button size="sm" variant="outline" onClick={clearAll}>
                    Clear filters
                  </Button>
                ) : undefined
              }
            />
          }
        />

        {search.hasNextPage ? (
          <div className="flex justify-center">
            <Button
              variant="outline"
              loading={search.isFetchingNextPage}
              onClick={() => void search.fetchNextPage()}
            >
              Load more
            </Button>
          </div>
        ) : null}
        {search.isFetchNextPageError ? (
          <p role="alert" className="text-center type-small text-danger">
            The next page could not be loaded. Try again.
          </p>
        ) : null}
      </div>
    </PageContainer>
  );
}

function Field({ label, children }: { label: string; children: (id: string) => ReactNode }) {
  const id = useId();
  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={id} className="type-small text-foreground-muted">
        {label}
      </label>
      {children(id)}
    </div>
  );
}

function SearchBox({ value, onSubmit }: { value: string; onSubmit: (q: string) => void }) {
  const [draft, setDraft] = useState(value);
  const [prev, setPrev] = useState(value);
  if (value !== prev) {
    setPrev(value);
    setDraft(value);
  }
  function submit(event: SyntheticEvent) {
    event.preventDefault();
    onSubmit(draft.trim());
  }
  return (
    <form role="search" onSubmit={submit} className="flex gap-2">
      <label htmlFor="explorer-q" className="sr-only">
        Search event titles and descriptions
      </label>
      <div className="relative flex-1">
        <Search
          aria-hidden="true"
          className="pointer-events-none absolute top-2.5 left-2.5 size-4 text-foreground-subtle"
        />
        <input
          id="explorer-q"
          type="search"
          value={draft}
          maxLength={200}
          placeholder="Search titles and descriptions"
          onChange={(e) => {
            setDraft(e.target.value);
          }}
          className={cn(fieldClass, "h-9 w-full pl-8")}
        />
      </div>
      <Button type="submit" variant="secondary">
        Search
      </Button>
    </form>
  );
}

function ActiveFilters({
  chips,
  onClear,
}: {
  chips: { key: string; label: string; remove: () => void }[];
  onClear: (() => void) | undefined;
}) {
  if (chips.length === 0 && !onClear) return null;
  return (
    <ul aria-label="Active filters" className="flex flex-wrap items-center gap-1.5">
      {chips.map((chip) => (
        <li key={chip.key}>
          <Button
            size="xs"
            variant="outline"
            onClick={chip.remove}
            aria-label={`Remove ${chip.label}`}
          >
            {chip.label}
            <X aria-hidden="true" />
          </Button>
        </li>
      ))}
      {onClear ? (
        <li>
          <Button size="xs" variant="ghost" onClick={onClear}>
            Clear all filters
          </Button>
        </li>
      ) : null}
    </ul>
  );
}
