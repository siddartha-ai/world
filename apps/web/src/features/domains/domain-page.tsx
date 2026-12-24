import { BarChart3, CalendarClock, Flag, Globe, Newspaper, Search } from "lucide-react";
import { useMemo, useState, type ReactNode } from "react";
import { Link, useSearchParams } from "react-router";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardActions,
  CardContent,
  CardFooter,
  CardHeader,
  CardHeading,
  CardTitle,
} from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState, ErrorState } from "@/components/ui/states";
import {
  EventDetailDrawer,
  EventFeed,
  feedFetchSize,
  useEventStats,
  useLatestEvents,
  type EventFilterParams,
} from "@/features/events";
import {
  CoverageChart,
  HeadlineList,
  MentionedCountries,
  useHeadlines,
  useNewsStats,
  type NewsFilters,
  type NewsTopic,
} from "@/features/news";
import {
  globalSearchString,
  PageContainer,
  PageHeader,
  rangeStart,
  timeRange,
  useGlobalFilters,
  type Section,
} from "@/features/shell";
import { useProviders } from "@/features/system-status";
import { ApiError } from "@/lib/api";
import { formatInteger, formatRelative } from "@/lib/format";
import {
  DOMAINS,
  HEADLINES_PROVIDER,
  otherEventsFeed,
  type Domain,
  type DomainFeed,
} from "./config";
import { SourceStatus } from "./source-status";

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

function isTopic(id: string): id is NewsTopic {
  return id in DOMAINS;
}

/**
 * A domain section (Geopolitics, Finance, Cyber…): the headlines about it, the
 * events its sources report, who writes about it and which sources feed the page.
 * Every region loads on its own, and says so when it has nothing.
 */
export function DomainPage({ section }: { section: Section }) {
  if (!isTopic(section.id)) throw new Error(`Not a domain section: ${section.id}`);
  return <DomainView section={section} domain={DOMAINS[section.id]} />;
}

function DomainView({ section, domain }: { section: Section; domain: Domain }) {
  const { range, country, setFilter } = useGlobalFilters();
  const [params, setParams] = useSearchParams();
  const [search, setSearch] = useState("");
  // Fixed while the filters are, so refreshing keeps the pages already loaded.
  const start = useMemo(() => rangeStart(range).toISOString(), [range]);
  const rangeLabel = timeRange(range).label.toLowerCase();

  const newsFilters: NewsFilters = { topic: domain.topic, country, start };
  const eventFilters: EventFilterParams = {
    categories: domain.categories,
    countries: country ? [country] : [],
    start,
  };
  const headlines = useHeadlines({ ...newsFilters, q: search });
  const newsStats = useNewsStats(newsFilters);
  const eventStats = useEventStats(eventFilters);
  const providers = useProviders();

  const eventParam = params.get("event");
  const selected = eventParam && UUID.test(eventParam) ? eventParam.toLowerCase() : null;
  const selectEvent = (id: string | null) => {
    setParams((current) => {
      const next = new URLSearchParams(current);
      if (id) next.set("event", id);
      else next.delete("event");
      return next;
    });
  };

  const events = eventStats.data?.events_detected;
  const feeds = domain.feeds.length > 0 ? domain.feeds : events ? [otherEventsFeed(domain)] : [];

  const pages = headlines.data?.pages ?? [];
  const stories = pages.flatMap((p) => p.items);
  const sources = pages[0]?.sources ?? [];
  const headlinesOff =
    providers.data !== undefined &&
    !providers.data.some((p) => p.slug === HEADLINES_PROVIDER && p.enabled);

  const globe = new URLSearchParams(globalSearchString(params));
  for (const category of domain.categories) globe.append("cat", category);
  const Icon = section.icon;

  return (
    <PageContainer width="wide" className="mx-auto max-w-7xl">
      <PageHeader
        title={section.label}
        icon={<Icon aria-hidden="true" />}
        description={section.summary}
        actions={
          events ? (
            <Button asChild size="sm" variant="outline">
              <Link to={`/?${globe.toString()}`}>
                <Globe aria-hidden="true" />
                Show on the globe
              </Link>
            </Button>
          ) : undefined
        }
      />

      <dl className="grid shrink-0 grid-cols-2 gap-px overflow-hidden rounded-md border border-border-subtle bg-border-subtle lg:grid-cols-4">
        <Tile
          label="Headlines"
          hint={`in the ${rangeLabel}`}
          loading={newsStats.isPending}
          value={newsStats.data && formatInteger(newsStats.data.stories)}
        />
        <Tile
          label="Outlets"
          hint={
            newsStats.data
              ? `${formatInteger(newsStats.data.articles)} articles, copies included`
              : "that published them"
          }
          loading={newsStats.isPending}
          value={newsStats.data && formatInteger(newsStats.data.outlets)}
        />
        <Tile
          label="Reported events"
          hint={
            domain.feeds.length > 0 || events
              ? `in the ${rangeLabel}`
              : "no event source for this topic yet"
          }
          loading={eventStats.isPending}
          value={events === undefined ? undefined : formatInteger(events)}
        />
        <Tile
          label="Newest headline"
          hint="of any topic, as read by GDELT"
          loading={newsStats.isPending}
          value={
            newsStats.data &&
            (newsStats.data.latest_seen_at ? formatRelative(newsStats.data.latest_seen_at) : "None")
          }
        />
      </dl>

      <div className="grid items-start gap-4 lg:grid-cols-[minmax(0,1fr)_22rem]">
        <Card aria-label="Headlines">
          <CardHeader className="flex-wrap">
            <CardHeading>
              <CardTitle className="flex items-center gap-1.5">
                <Newspaper aria-hidden="true" className="size-4 text-foreground-subtle" />
                Headlines
              </CardTitle>
            </CardHeading>
            <CardActions className="min-w-0">
              {headlines.isError && headlines.data ? (
                <span className="type-small text-warning">Not refreshed</span>
              ) : null}
              <HeadlineSearch key={section.id} onSearch={setSearch} />
            </CardActions>
          </CardHeader>
          <CardContent className="p-0">
            {headlines.data ? (
              stories.length > 0 ? (
                <HeadlineList stories={stories} topic={domain.topic} />
              ) : search || country ? (
                <EmptyState
                  kind="no-results"
                  title="No headlines match"
                  description="Try other words, all countries or a longer time range."
                />
              ) : (
                <EmptyState
                  kind={headlinesOff ? "unavailable" : "empty"}
                  title={
                    headlinesOff ? "Headlines are turned off" : `No headlines in the ${rangeLabel}`
                  }
                  description={
                    headlinesOff
                      ? "Turn the headlines source on to fill this page. The Sources panel shows the setting."
                      : "New ones are read every 15 minutes while the worker is running."
                  }
                />
              )
            ) : headlines.isPending ? (
              <LoadingRows label="Loading headlines" rows={6} />
            ) : (
              <ErrorState
                title="Headlines could not be loaded"
                reference={
                  headlines.error instanceof ApiError ? headlines.error.requestId : undefined
                }
                action={
                  <Button size="sm" variant="outline" onClick={() => void headlines.refetch()}>
                    Retry
                  </Button>
                }
              />
            )}
            {headlines.hasNextPage ? (
              <div className="flex justify-center border-t border-border-subtle p-2">
                <Button
                  size="sm"
                  variant="outline"
                  loading={headlines.isFetchingNextPage}
                  onClick={() => void headlines.fetchNextPage()}
                >
                  Show more headlines
                </Button>
              </div>
            ) : null}
          </CardContent>
          {stories.length > 0 ? (
            <CardFooter className="flex-wrap">
              <span>
                Written by the outlets and sorted by words in the headline; WorldNexus has not
                checked them.
              </span>
              {sources.map((source) => (
                <a
                  key={source.slug}
                  href={source.terms_url ?? source.homepage_url ?? undefined}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-accent underline-offset-2 hover:underline focus-visible:focus-ring"
                >
                  {source.attribution}
                </a>
              ))}
            </CardFooter>
          ) : null}
        </Card>

        <div className="flex min-w-0 flex-col gap-4">
          {feeds.map((feed) => (
            <DomainEventFeed
              key={feed.id}
              feed={feed}
              country={country}
              start={start}
              rangeLabel={rangeLabel}
              selectedId={selected}
              onSelect={selectEvent}
            />
          ))}
          <PanelCard title="Headlines over time" icon={<BarChart3 aria-hidden="true" />}>
            {newsStats.data ? (
              <CoverageChart stats={newsStats.data} />
            ) : (
              <StatsFallback loading={newsStats.isPending} />
            )}
          </PanelCard>
          <PanelCard
            title="Countries mentioned most"
            icon={<Flag aria-hidden="true" />}
            flush={Boolean(newsStats.data?.countries.length)}
          >
            {newsStats.data ? (
              newsStats.data.countries.length > 0 ? (
                <MentionedCountries
                  countries={newsStats.data.countries}
                  onSelect={(code) => {
                    setFilter("country", code);
                  }}
                />
              ) : (
                <p className="type-small text-foreground-muted">No country is mentioned yet.</p>
              )
            ) : (
              <StatsFallback loading={newsStats.isPending} />
            )}
          </PanelCard>
          <SourceStatus slugs={domain.providers} notConnected={domain.notConnected} />
        </div>
      </div>

      <EventDetailDrawer
        eventId={selected}
        actions={
          selected ? (
            <Button asChild size="sm" variant="outline">
              <Link to={`/events/${selected}`}>Open full page</Link>
            </Button>
          ) : undefined
        }
        onClose={() => {
          selectEvent(null);
        }}
      />
    </PageContainer>
  );
}

function DomainEventFeed({
  feed,
  country,
  start,
  rangeLabel,
  selectedId,
  onSelect,
}: {
  feed: DomainFeed;
  country: string | null;
  start: string;
  rangeLabel: string;
  selectedId: string | null;
  onSelect: (id: string) => void;
}) {
  const rows = feed.limit ?? 8;
  // A list shown whatever the time range is not about places either.
  const query = useLatestEvents(
    {
      categories: feed.categories,
      sources: feed.sources,
      countries: country && !feed.anyTime ? [country] : [],
      start: feed.anyTime ? undefined : start,
    },
    feedFetchSize(rows),
  );
  return (
    <EventFeed
      title={feed.title}
      icon={CalendarClock}
      page={query.data}
      rows={rows}
      loading={query.isPending}
      error={query.error}
      onRetry={() => void query.refetch()}
      onSelect={onSelect}
      selectedId={selectedId}
      emptyTitle={feed.anyTime ? "Nothing stored yet" : `None in the ${rangeLabel}`}
      emptyDescription={feed.emptyDescription}
    />
  );
}

function HeadlineSearch({ onSearch }: { onSearch: (q: string) => void }) {
  const [text, setText] = useState("");
  return (
    <form
      role="search"
      aria-label="Headlines"
      className="flex min-w-0 items-center gap-1"
      onSubmit={(e) => {
        e.preventDefault();
        const q = text.trim();
        // The API searches from two characters on; fewer means no search.
        onSearch(q.length >= 2 ? q : "");
      }}
    >
      <input
        type="search"
        aria-label="Words in the headline"
        placeholder="Words in the headline"
        value={text}
        maxLength={200}
        onChange={(e) => {
          setText(e.target.value);
          if (e.target.value === "") onSearch("");
        }}
        className="h-7 w-44 min-w-0 rounded-md border border-border bg-surface-3 px-2 type-small text-foreground placeholder:text-foreground-subtle focus-visible:focus-ring"
      />
      <Button type="submit" size="icon-xs" variant="ghost" aria-label="Search headlines">
        <Search aria-hidden="true" />
      </Button>
    </form>
  );
}

function Tile({
  label,
  hint,
  value,
  loading,
}: {
  label: string;
  hint: string;
  value: string | undefined;
  loading: boolean;
}) {
  return (
    <div className="flex min-w-0 flex-col gap-0.5 bg-surface-1 px-3 py-2">
      <dt className="type-small text-foreground-muted">{label}</dt>
      <dd className="type-heading text-foreground tabular-nums">
        {value ??
          (loading ? (
            <Skeleton className="my-1 h-6 w-14" aria-label="Loading" />
          ) : (
            <span className="text-foreground-subtle" title="Unavailable">
              —
            </span>
          ))}
      </dd>
      <dd className="type-small text-foreground-subtle">
        {value === undefined && !loading ? "Unavailable right now" : hint}
      </dd>
    </div>
  );
}

function PanelCard({
  title,
  icon,
  flush = false,
  children,
}: {
  title: string;
  icon: ReactNode;
  /** The content brings its own padding. */
  flush?: boolean;
  children: ReactNode;
}) {
  return (
    <Card>
      <CardHeader>
        <CardHeading>
          <CardTitle className="flex items-center gap-1.5 [&_svg]:size-4 [&_svg]:text-foreground-subtle">
            {icon}
            {title}
          </CardTitle>
        </CardHeading>
      </CardHeader>
      <CardContent className={flush ? "p-0" : undefined}>{children}</CardContent>
    </Card>
  );
}

function StatsFallback({ loading }: { loading: boolean }) {
  return loading ? (
    <LoadingRows label="Loading" rows={2} />
  ) : (
    <p className="type-small text-foreground-muted">Unavailable right now.</p>
  );
}

function LoadingRows({ label, rows }: { label: string; rows: number }) {
  return (
    <div className="flex flex-col gap-3 p-3" aria-label={label}>
      {Array.from({ length: rows }, (_, i) => (
        <Skeleton key={i} className="h-9 w-full" />
      ))}
    </div>
  );
}
