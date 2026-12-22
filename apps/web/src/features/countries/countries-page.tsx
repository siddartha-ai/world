import { Globe2 } from "lucide-react";
import { useId, useMemo, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardHeading,
  CardTitle,
} from "@/components/ui/card";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { Skeleton } from "@/components/ui/skeleton";
import { RiskOverviewCard } from "@/features/risk";
import { PageContainer, PageHeader, useCountries } from "@/features/shell";
import { ActivityMap } from "./activity-map";
import { useCountryActivity } from "./api";
import { MAX_COMPARE, WINDOWS, parseWindow, windowLabel } from "./labels";
import { WindowPicker } from "./window-picker";

/** Pick a country on the map or from the list, or several to compare. */
export function CountriesPage() {
  const [params, setParams] = useSearchParams();
  const days = parseWindow(params.get("days"));
  const navigate = useNavigate();
  const countries = useCountries();
  const activity = useCountryActivity(days);
  const [search, setSearch] = useState("");
  const [picked, setPicked] = useState<string[]>([]);
  const searchId = useId();

  const counts = useMemo(
    () => new Map((activity.data ?? []).map((a) => [a.code, a.events])),
    [activity.data],
  );
  const shown = useMemo(() => {
    const needle = search.trim().toLowerCase();
    const all = countries.data ?? [];
    const matching = needle
      ? all.filter((c) => c.name.toLowerCase().includes(needle) || c.code.toLowerCase() === needle)
      : all;
    return [...matching].sort(
      (a, b) =>
        (counts.get(b.code) ?? 0) - (counts.get(a.code) ?? 0) || a.name.localeCompare(b.name),
    );
  }, [countries.data, counts, search]);

  const toggle = (code: string) => {
    setPicked((current) =>
      current.includes(code)
        ? current.filter((c) => c !== code)
        : current.length < MAX_COMPARE
          ? [...current, code]
          : current,
    );
  };
  const open = (code: string) => {
    void navigate(`/countries/${code}?days=${String(days)}`);
  };

  return (
    <PageContainer>
      <PageHeader
        title="Country Intelligence"
        icon={<Globe2 aria-hidden="true" />}
        description="Sourced profiles built only from stored events: counts, lists and timelines, each with its sources. No scores or estimates."
        actions={
          <WindowPicker
            value={days}
            options={WINDOWS}
            onChange={(value) => {
              setParams((p) => {
                const next = new URLSearchParams(p);
                next.set("days", String(value));
                return next;
              });
            }}
          />
        }
      />
      <Card>
        <CardHeader>
          <CardHeading>
            <CardTitle>Countries with events</CardTitle>
            <CardDescription>
              {windowLabel(days)}. Each dot sits at the average of a country's located events and
              grows with their number; countries without a precise location are only in the list.
            </CardDescription>
          </CardHeading>
        </CardHeader>
        <CardContent>
          {activity.isPending ? (
            <Skeleton className="h-64 w-full" />
          ) : activity.isError ? (
            <ErrorState density="compact" title="Activity could not be loaded" />
          ) : activity.data.length === 0 ? (
            <EmptyState
              density="compact"
              kind="empty"
              title="No events in this period"
              description="Enable a provider and run ingestion to see countries here."
            />
          ) : (
            <ActivityMap countries={activity.data} onOpen={open} />
          )}
        </CardContent>
      </Card>
      <RiskOverviewCard linkTo={(code) => `/countries/${code}?days=${String(days)}`} />
      <Card>
        <CardHeader>
          <CardHeading>
            <CardTitle>All countries</CardTitle>
            <CardDescription>
              Every ISO 3166-1 country. Select up to {MAX_COMPARE} to compare.
            </CardDescription>
          </CardHeading>
        </CardHeader>
        <CardContent className="flex flex-col gap-3">
          <div className="flex flex-wrap items-center gap-2">
            <label htmlFor={searchId} className="sr-only">
              Search countries
            </label>
            <input
              id={searchId}
              type="search"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
              }}
              placeholder="Search by name or code"
              className="h-8 min-w-56 flex-1 rounded-md border border-border bg-surface-1 px-2 text-sm text-foreground placeholder:text-foreground-subtle focus-visible:focus-ring"
            />
            <Button
              size="sm"
              disabled={picked.length < 2}
              onClick={() => {
                void navigate(`/countries/compare?codes=${picked.join(",")}&days=${String(days)}`);
              }}
            >
              Compare {picked.length > 0 ? `(${String(picked.length)})` : ""}
            </Button>
          </div>
          {countries.isPending ? (
            <Skeleton className="h-40 w-full" />
          ) : countries.isError ? (
            <ErrorState density="compact" title="Countries could not be loaded" />
          ) : shown.length === 0 ? (
            <EmptyState density="compact" kind="no-results" title="No country matches" />
          ) : (
            <ul
              className="grid max-h-96 grid-cols-1 gap-1 overflow-y-auto sm:grid-cols-2 lg:grid-cols-3"
              aria-label="Countries"
            >
              {shown.map((country) => {
                const events = counts.get(country.code) ?? 0;
                const checked = picked.includes(country.code);
                return (
                  <li
                    key={country.code}
                    className="flex items-center gap-2 rounded-sm px-1 py-0.5 hover:bg-surface-2"
                  >
                    <input
                      type="checkbox"
                      checked={checked}
                      disabled={!checked && picked.length >= MAX_COMPARE}
                      onChange={() => {
                        toggle(country.code);
                      }}
                      aria-label={`Compare ${country.name}`}
                    />
                    <Link
                      to={`/countries/${country.code}?days=${String(days)}`}
                      className="flex flex-1 items-center justify-between gap-2 text-sm text-foreground hover:underline focus-visible:focus-ring"
                    >
                      <span>
                        {country.name}{" "}
                        <span className="text-foreground-subtle">{country.code}</span>
                      </span>
                      <span className="type-small text-foreground-muted">
                        {events > 0 ? `${String(events)} events` : ""}
                      </span>
                    </Link>
                  </li>
                );
              })}
            </ul>
          )}
        </CardContent>
      </Card>
    </PageContainer>
  );
}
