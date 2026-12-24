import { ChevronRight } from "lucide-react";
import { useDeferredValue, useState } from "react";
import { Link } from "react-router";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";
import { useCountryActivity } from "@/features/countries";
import { formatInteger, formatRelative } from "@/lib/format";
import { useDocumentTitle } from "@/lib/use-document-title";
import { MobileHeading, MobilePage } from "./ui";

const ACTIVITY_DAYS = 30;

/** Countries with events in the last 30 days, busiest first, with a name filter. */
export function MobileCountriesPage() {
  useDocumentTitle("Countries");
  const activity = useCountryActivity(ACTIVITY_DAYS);
  const [query, setQuery] = useState("");
  const deferred = useDeferredValue(query.trim().toLowerCase());
  const countries = [...(activity.data ?? [])]
    .sort((a, b) => b.events - a.events)
    .filter(
      (c) =>
        !deferred || c.name.toLowerCase().includes(deferred) || c.code.toLowerCase() === deferred,
    );

  return (
    <MobilePage>
      <MobileHeading title="Countries" description="Countries with events in the last 30 days." />
      <label htmlFor="country-filter" className="sr-only">
        Filter countries
      </label>
      <input
        id="country-filter"
        type="search"
        value={query}
        enterKeyHint="search"
        autoComplete="off"
        placeholder="Filter countries"
        onChange={(e) => {
          setQuery(e.target.value);
        }}
        className="min-h-11 rounded-md border border-border bg-surface-2 px-3 text-base text-foreground placeholder:text-foreground-subtle focus-visible:focus-ring"
      />
      {activity.isPending ? (
        <LoadingState label="Loading countries…" />
      ) : activity.isError ? (
        <ErrorState title="Countries could not be loaded" description={activity.error.message} />
      ) : countries.length === 0 ? (
        <EmptyState
          kind={deferred ? "no-results" : "empty"}
          title={deferred ? "No matching country" : "No country has events in this period"}
          description={deferred ? "Search covers every country, including quiet ones." : undefined}
        />
      ) : (
        <ul
          aria-label="Countries"
          className="flex flex-col divide-y divide-border-subtle rounded-lg border border-border-subtle bg-surface-1"
        >
          {countries.map((c) => (
            <li key={c.code}>
              <Link
                to={`/m/countries/${c.code}`}
                className="flex min-h-14 items-center gap-3 px-3 py-2 focus-visible:focus-ring active:bg-surface-2"
              >
                <span className="flex min-w-0 flex-1 flex-col">
                  <span className="truncate font-medium text-foreground">{c.name}</span>
                  <span className="text-xs text-foreground-muted">
                    Updated {formatRelative(c.last_seen_at)}
                  </span>
                </span>
                <span className="text-sm text-foreground-muted tabular-nums">
                  {formatInteger(c.events)} {c.events === 1 ? "event" : "events"}
                </span>
                <ChevronRight aria-hidden="true" className="size-4 text-foreground-subtle" />
              </Link>
            </li>
          ))}
        </ul>
      )}
    </MobilePage>
  );
}
