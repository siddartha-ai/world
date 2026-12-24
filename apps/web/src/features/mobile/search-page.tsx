import { ChevronRight } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router";
import { Button } from "@/components/ui/button";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";
import { useEventSearch } from "@/features/events";
import { useCountries } from "@/features/shell";
import { useDocumentTitle } from "@/lib/use-document-title";
import { FEED_PAGE_SIZE } from "./feed-page";
import { EventCard, MobileHeading, MobilePage } from "./ui";

export const MIN_QUERY_LENGTH = 2;
export const MAX_QUERY_LENGTH = 200;
const DEBOUNCE_MS = 300;
const MAX_COUNTRY_MATCHES = 5;

/** Search events by text and jump to countries by name, with the query in the URL. */
export function MobileSearchPage() {
  useDocumentTitle("Search");
  const [params, setParams] = useSearchParams();
  const committed = params.get("q") ?? "";
  const [text, setText] = useState(committed);

  // Writes the query to the URL once typing pauses; replace keeps history short.
  useEffect(() => {
    const handle = window.setTimeout(() => {
      const value = text.trim().slice(0, MAX_QUERY_LENGTH);
      if (value === committed) return;
      setParams(value ? { q: value } : {}, { replace: true });
    }, DEBOUNCE_MS);
    return () => {
      window.clearTimeout(handle);
    };
  }, [text, committed, setParams]);

  const query = committed.trim();
  return (
    <MobilePage>
      <MobileHeading
        title="Search"
        description="Event titles and descriptions, and country names."
      />
      <form
        role="search"
        onSubmit={(e) => {
          e.preventDefault();
          const value = text.trim().slice(0, MAX_QUERY_LENGTH);
          setParams(value ? { q: value } : {}, { replace: true });
          (document.activeElement as HTMLElement | null)?.blur();
        }}
      >
        <label htmlFor="mobile-search" className="sr-only">
          Search events and countries
        </label>
        <input
          id="mobile-search"
          type="search"
          value={text}
          maxLength={MAX_QUERY_LENGTH}
          enterKeyHint="search"
          autoComplete="off"
          autoCapitalize="off"
          placeholder="Earthquake, flood, Japan…"
          onChange={(e) => {
            setText(e.target.value);
          }}
          className="min-h-12 w-full rounded-md border border-border bg-surface-2 px-3 text-base text-foreground placeholder:text-foreground-subtle focus-visible:focus-ring"
        />
      </form>
      {query.length < MIN_QUERY_LENGTH ? (
        <p className="px-1 type-small text-foreground-muted">
          Type at least {MIN_QUERY_LENGTH} characters.
        </p>
      ) : (
        <>
          <CountryMatches query={query} />
          <EventResults query={query} />
        </>
      )}
    </MobilePage>
  );
}

function CountryMatches({ query }: { query: string }) {
  const countries = useCountries();
  const needle = query.toLowerCase();
  const matches = (countries.data ?? [])
    .filter(
      (c) =>
        c.name.toLowerCase().includes(needle) ||
        c.code.toLowerCase() === needle ||
        c.alpha3.toLowerCase() === needle,
    )
    .slice(0, MAX_COUNTRY_MATCHES);
  if (matches.length === 0) return null;
  return (
    <section aria-labelledby="country-matches" className="flex flex-col gap-2">
      <h2 id="country-matches" className="type-heading text-foreground">
        Countries
      </h2>
      <ul className="flex flex-col divide-y divide-border-subtle rounded-lg border border-border-subtle bg-surface-1">
        {matches.map((c) => (
          <li key={c.code}>
            <Link
              to={`/m/countries/${c.code}`}
              className="flex min-h-12 items-center justify-between gap-2 px-3 focus-visible:focus-ring active:bg-surface-2"
            >
              <span className="text-foreground">{c.name}</span>
              <ChevronRight aria-hidden="true" className="size-4 text-foreground-subtle" />
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}

function EventResults({ query }: { query: string }) {
  const search = useEventSearch({ q: query }, "newest", FEED_PAGE_SIZE);
  const items = search.data?.pages.flatMap((p) => p.items) ?? [];
  return (
    <section aria-labelledby="event-results" className="flex flex-col gap-2">
      <h2 id="event-results" className="type-heading text-foreground">
        Events
      </h2>
      {search.isPending ? (
        <LoadingState label="Searching…" />
      ) : search.isError ? (
        <ErrorState title="Search failed" description={search.error.message} />
      ) : items.length === 0 ? (
        <EmptyState kind="no-results" title={`No events match "${query}"`} />
      ) : (
        <>
          <ul aria-label="Matching events" className="flex flex-col gap-2">
            {items.map((event) => (
              <EventCard key={event.id} event={event} />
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
          ) : null}
        </>
      )}
    </section>
  );
}
