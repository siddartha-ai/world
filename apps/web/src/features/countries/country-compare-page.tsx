import { Columns3, X } from "lucide-react";
import { useId, useMemo } from "react";
import { Link, useSearchParams } from "react-router";
import { Badge } from "@/components/ui/badge";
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
import { PageContainer, PageHeader, useCountries } from "@/features/shell";
import { formatDateTime } from "@/lib/format";
import { useCountryProfiles, type CountryProfile } from "./api";
import {
  MAX_COMPARE,
  SECTION_STATUS,
  WINDOWS,
  categoryName,
  parseCodes,
  parseWindow,
  windowLabel,
} from "./labels";
import { WindowPicker } from "./window-picker";

/** Side-by-side comparison of up to four country profiles over one window. */
export function CountryComparePage() {
  const [params, setParams] = useSearchParams();
  const days = parseWindow(params.get("days"));
  const codes = parseCodes(params.get("codes"));
  const countries = useCountries();
  const results = useCountryProfiles(codes, days);
  const addId = useId();

  const setCodes = (next: string[]) => {
    setParams((p) => {
      const out = new URLSearchParams(p);
      if (next.length > 0) out.set("codes", next.join(","));
      else out.delete("codes");
      return out;
    });
  };

  const loaded = results.map((r) => r.data).filter((d): d is CountryProfile => d !== undefined);
  const pending = results.some((r) => r.isPending);
  const failed = codes.filter((_, i) => results[i]?.isError);

  const categories = useMemo(() => {
    const all = new Set<string>();
    for (const p of loaded) for (const c of p.overview.by_category) all.add(c.category);
    return [...all].sort();
  }, [loaded]);

  const options = (countries.data ?? []).filter((c) => !codes.includes(c.code));

  return (
    <PageContainer>
      <PageHeader
        title="Compare countries"
        icon={<Columns3 aria-hidden="true" />}
        description={`${windowLabel(days)}. Counts of stored events only; no scores or rankings.`}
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
            <CardTitle>Countries</CardTitle>
            <CardDescription>Up to {MAX_COMPARE} countries.</CardDescription>
          </CardHeading>
        </CardHeader>
        <CardContent className="flex flex-wrap items-center gap-2">
          {codes.map((code) => {
            const name = countries.data?.find((c) => c.code === code)?.name ?? code;
            return (
              <Badge key={code} tone="neutral">
                {name}
                <button
                  type="button"
                  className="ml-1 rounded-sm focus-visible:focus-ring"
                  aria-label={`Remove ${name}`}
                  onClick={() => {
                    setCodes(codes.filter((c) => c !== code));
                  }}
                >
                  <X aria-hidden="true" className="size-3" />
                </button>
              </Badge>
            );
          })}
          {codes.length < MAX_COMPARE ? (
            <>
              <label htmlFor={addId} className="sr-only">
                Add a country
              </label>
              <select
                id={addId}
                value=""
                onChange={(e) => {
                  if (e.target.value) setCodes([...codes, e.target.value]);
                }}
                className="h-8 rounded-md border border-border bg-surface-1 px-2 text-sm text-foreground focus-visible:focus-ring"
              >
                <option value="">Add a country…</option>
                {options.map((c) => (
                  <option key={c.code} value={c.code}>
                    {c.name}
                  </option>
                ))}
              </select>
            </>
          ) : null}
        </CardContent>
      </Card>
      {codes.length === 0 ? (
        <EmptyState
          kind="empty"
          title="No countries selected"
          description="Add countries above, or pick them on the Country Intelligence page."
          action={
            <Button size="sm" asChild>
              <Link to={`/countries?days=${String(days)}`}>Country Intelligence</Link>
            </Button>
          }
        />
      ) : (
        <Card>
          <CardHeader>
            <CardHeading>
              <CardTitle>Side by side</CardTitle>
            </CardHeading>
          </CardHeader>
          <CardContent className="flex flex-col gap-3">
            {failed.length > 0 ? (
              <ErrorState
                density="compact"
                title={`Could not load ${failed.join(", ")}`}
                description="The code may not be an ISO 3166-1 country, or the API is unavailable."
              />
            ) : null}
            {pending && loaded.length === 0 ? (
              <Skeleton className="h-48 w-full" />
            ) : loaded.length > 0 ? (
              <CompareTable profiles={loaded} categories={categories} days={days} />
            ) : null}
          </CardContent>
        </Card>
      )}
    </PageContainer>
  );
}

function CompareTable({
  profiles,
  categories,
  days,
}: {
  profiles: CountryProfile[];
  categories: string[];
  days: number;
}) {
  const sectionKeys = profiles[0]?.sections.map((s) => ({ key: s.key, title: s.title })) ?? [];
  const cell = "border-b border-border-subtle px-2 py-1.5 text-left align-top";
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-lg border-collapse text-sm">
        <caption className="sr-only">Country comparison, {windowLabel(days)}</caption>
        <thead>
          <tr>
            <th scope="col" className={`${cell} text-foreground-muted`}>
              Measure
            </th>
            {profiles.map((p) => (
              <th key={p.country.code} scope="col" className={`${cell} text-foreground`}>
                <Link
                  to={`/countries/${p.country.code}?days=${String(days)}`}
                  className="text-accent hover:underline focus-visible:focus-ring"
                >
                  {p.country.name}
                </Link>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          <tr>
            <th scope="row" className={`${cell} font-medium text-foreground-muted`}>
              Events
            </th>
            {profiles.map((p) => (
              <td key={p.country.code} className={`${cell} font-semibold text-foreground`}>
                {p.overview.total_events}
              </td>
            ))}
          </tr>
          {categories.map((category) => (
            <tr key={category}>
              <th scope="row" className={`${cell} font-normal text-foreground-muted`}>
                {categoryName(category)}
              </th>
              {profiles.map((p) => (
                <td key={p.country.code} className={`${cell} text-foreground`}>
                  {p.overview.by_category.find((c) => c.category === category)?.events ?? 0}
                </td>
              ))}
            </tr>
          ))}
          <tr>
            <th scope="row" className={`${cell} font-medium text-foreground-muted`}>
              Last updated
            </th>
            {profiles.map((p) => (
              <td key={p.country.code} className={`${cell} text-foreground`}>
                {p.overview.last_updated_at ? formatDateTime(p.overview.last_updated_at) : "Never"}
              </td>
            ))}
          </tr>
          {sectionKeys.map(({ key, title }) => (
            <tr key={key}>
              <th scope="row" className={`${cell} font-normal text-foreground-muted`}>
                {title}
              </th>
              {profiles.map((p) => {
                const section = p.sections.find((s) => s.key === key);
                const status = section ? SECTION_STATUS[section.status] : undefined;
                return (
                  <td key={p.country.code} className={cell}>
                    {section && status ? (
                      <Badge tone={status.tone} size="sm">
                        {section.status === "available"
                          ? `${String(section.event_count)} events`
                          : status.label}
                      </Badge>
                    ) : (
                      "—"
                    )}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
