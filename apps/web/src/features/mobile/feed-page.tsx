import { BookmarkPlus, RefreshCw, SlidersHorizontal } from "lucide-react";
import { useMemo, useState, type SyntheticEvent } from "react";
import { useSearchParams } from "react-router";
import { Button } from "@/components/ui/button";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";
import { groupByArticle, moreFromArticle, useCategories, useEventSearch } from "@/features/events";
import { MAX_NAME_LENGTH, REGIONS, useWatchlists } from "@/features/overview";
import { TIME_RANGES } from "@/features/shell";
import { SEVERITY_LABELS, SEVERITY_LEVELS, type SeverityLevel } from "@/lib/severity";
import { useDocumentTitle } from "@/lib/use-document-title";
import { feedFilters, feedSearch, feedWindow, hasNarrowing, parseFeedState } from "./filters";
import { Chip, ChipRow, EventCard, MobileHeading, MobilePage } from "./ui";

export const FEED_PAGE_SIZE = 20;

function toggled<T>(values: readonly T[], value: T): T[] {
  return values.includes(value) ? values.filter((v) => v !== value) : [...values, value];
}

/**
 * The mobile event feed: newest events first, 20 at a time, filtered by
 * time range, category, severity, region and country through the URL.
 */
export function MobileFeedPage() {
  useDocumentTitle("Feed");
  const [params, setParams] = useSearchParams();
  const state = parseFeedState(params);
  // The window ends when the feed was loaded (or refreshed), so paging is stable.
  const [now, setNow] = useState(() => new Date());
  const key = params.toString();
  const upcoming = params.get("when") === "upcoming";
  const filters = useMemo(
    () => feedWindow(feedFilters(parseFeedState(new URLSearchParams(key)), now), upcoming, now),
    [key, upcoming, now],
  );
  const search = useEventSearch(filters, upcoming ? "oldest" : "newest", FEED_PAGE_SIZE);
  const categories = useCategories();
  const [showFilters, setShowFilters] = useState(false);
  const groups = groupByArticle(search.data?.pages.flatMap((p) => p.items) ?? []);

  function update(mutate: (next: URLSearchParams) => void) {
    const next = new URLSearchParams(params);
    mutate(next);
    setParams(next, { replace: true });
  }

  const rangeLabel = TIME_RANGES.find((r) => r.id === state.range)?.label ?? "";

  return (
    <MobilePage>
      <div className="flex items-start justify-between gap-2">
        <MobileHeading
          title={upcoming ? "Upcoming events" : "Latest events"}
          description={`${upcoming ? "Forecasts and announced warnings" : rangeLabel}${hasNarrowing(state) ? " · filtered" : ""}`}
        />
        <Button
          variant="ghost"
          size="icon"
          className="size-11"
          aria-label="Refresh feed"
          onClick={() => {
            setNow(new Date());
          }}
        >
          <RefreshCw
            aria-hidden="true"
            className={search.isFetching ? "motion-safe:animate-spin" : ""}
          />
        </Button>
      </div>

      <ChipRow label="Time range">
        {TIME_RANGES.map((r) => (
          <Chip
            key={r.id}
            pressed={!upcoming && state.range === r.id}
            onClick={() => {
              update((next) => {
                next.set("range", r.id);
                next.delete("when");
              });
            }}
          >
            {r.short}
          </Chip>
        ))}
        <Chip
          pressed={upcoming}
          onClick={() => {
            update((next) => {
              if (upcoming) next.delete("when");
              else next.set("when", "upcoming");
            });
          }}
        >
          Upcoming
        </Chip>
        <Chip
          pressed={showFilters}
          onClick={() => {
            setShowFilters((v) => !v);
          }}
        >
          <SlidersHorizontal aria-hidden="true" className="size-4" />
          Filters
        </Chip>
      </ChipRow>

      {showFilters ? (
        <section
          aria-label="Filters"
          className="flex flex-col gap-3 rounded-lg border border-border-subtle bg-surface-1 p-3"
        >
          <ChipRow label="Categories">
            {(categories.data ?? []).map((c) => (
              <Chip
                key={c.slug}
                pressed={state.categories.includes(c.slug)}
                onClick={() => {
                  update((next) => {
                    next.delete("cat");
                    for (const slug of toggled(state.categories, c.slug)) next.append("cat", slug);
                  });
                }}
              >
                {c.name}
              </Chip>
            ))}
          </ChipRow>
          <ChipRow label="Severity">
            {SEVERITY_LEVELS.map((level: SeverityLevel) => (
              <Chip
                key={level}
                pressed={state.severities.includes(level)}
                onClick={() => {
                  update((next) => {
                    next.delete("sev");
                    for (const s of toggled(state.severities, level)) next.append("sev", s);
                  });
                }}
              >
                {SEVERITY_LABELS[level]}
              </Chip>
            ))}
          </ChipRow>
          <label className="flex flex-col gap-1 text-sm text-foreground-muted">
            Region
            <select
              value={state.region}
              onChange={(e) => {
                const value = e.target.value;
                update((next) => {
                  if (value === "world") next.delete("region");
                  else next.set("region", value);
                });
              }}
              className="min-h-11 rounded-md border border-border bg-surface-2 px-3 text-base text-foreground focus-visible:focus-ring"
            >
              {REGIONS.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.label}
                </option>
              ))}
            </select>
          </label>
          {hasNarrowing(state) ? (
            <Button
              variant="outline"
              className="min-h-11"
              onClick={() => {
                update((next) => {
                  for (const key of ["cat", "sev", "region", "country"]) next.delete(key);
                });
              }}
            >
              Clear filters
            </Button>
          ) : null}
          <SaveWatchlist search={feedSearch(params)} />
        </section>
      ) : null}

      {search.isPending ? (
        <LoadingState label="Loading events…" />
      ) : search.isError ? (
        <ErrorState
          title="Events could not be loaded"
          description={search.error.message}
          action={
            <Button
              onClick={() => {
                void search.refetch();
              }}
            >
              Try again
            </Button>
          }
        />
      ) : groups.length === 0 ? (
        <EmptyState
          kind={hasNarrowing(state) ? "no-results" : "empty"}
          title={upcoming ? "Nothing announced" : "No events in this period"}
          description="Try a longer time range or fewer filters."
        />
      ) : (
        <>
          <ul aria-label="Events" className="flex flex-col gap-2">
            {groups.map((group) => (
              <EventCard
                key={group.event.id}
                event={group.event}
                now={now}
                more={moreFromArticle(group)}
              />
            ))}
          </ul>
          {search.hasNextPage ? (
            <Button
              variant="secondary"
              className="min-h-11"
              loading={search.isFetchingNextPage}
              onClick={() => {
                void search.fetchNextPage();
              }}
            >
              Load more
            </Button>
          ) : (
            <p className="py-2 text-center type-small text-foreground-muted">End of the list</p>
          )}
        </>
      )}
    </MobilePage>
  );
}

function SaveWatchlist({ search }: { search: string }) {
  const { save } = useWatchlists();
  const [name, setName] = useState("");
  const [saved, setSaved] = useState<string | null>(null);
  function submit(event: SyntheticEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmed = name.trim();
    if (!trimmed) return;
    save(trimmed, search);
    setSaved(trimmed);
    setName("");
  }
  return (
    <form onSubmit={submit} className="flex flex-col gap-1.5">
      <label htmlFor="watchlist-name" className="text-sm text-foreground-muted">
        Save these filters as a watchlist (on this device)
      </label>
      <div className="flex gap-2">
        <input
          id="watchlist-name"
          value={name}
          maxLength={MAX_NAME_LENGTH}
          enterKeyHint="done"
          placeholder="e.g. Severe weather"
          onChange={(e) => {
            setName(e.target.value);
          }}
          className="min-h-11 min-w-0 flex-1 rounded-md border border-border bg-surface-2 px-3 text-base text-foreground placeholder:text-foreground-subtle focus-visible:focus-ring"
        />
        <Button type="submit" className="min-h-11" disabled={!name.trim()}>
          <BookmarkPlus aria-hidden="true" />
          Save
        </Button>
      </div>
      <p role="status" className="type-small text-foreground-muted">
        {saved ? `Saved "${saved}".` : ""}
      </p>
    </form>
  );
}
