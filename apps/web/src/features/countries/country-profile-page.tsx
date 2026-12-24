import { ExternalLink, Flag } from "lucide-react";
import { Link, useParams, useSearchParams } from "react-router";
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
import { SeverityBadge } from "@/components/severity";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { Skeleton } from "@/components/ui/skeleton";
import { CorrelationsDrawer } from "@/features/correlations";
import { EvidenceDrawer } from "@/features/evidence";
import { CountryRiskCard } from "@/features/risk";
import { PageContainer, PageHeader } from "@/features/shell";
import { ApiError } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { isSeverityLevel } from "@/lib/severity";
import { useDocumentTitle } from "@/lib/use-document-title";
import { safeExternalUrl } from "@/lib/url";
import {
  useCountryProfile,
  type CountryProfile,
  type ProfileEvent,
  type ProfileSection,
} from "./api";
import { SECTION_STATUS, WINDOWS, categoryName, parseWindow, windowLabel } from "./labels";
import { TimelineChart } from "./timeline-chart";
import { WindowPicker } from "./window-picker";

/** One country's sourced profile: overview, sections by topic, timeline and relations. */
export function CountryProfilePage() {
  const { code = "" } = useParams();
  const upper = code.toUpperCase();
  const [params, setParams] = useSearchParams();
  const days = parseWindow(params.get("days"));
  const profile = useCountryProfile(upper, days);

  const picker = (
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
  );

  useDocumentTitle(profile.data?.country.name ?? null);

  if (profile.isPending) {
    return (
      <PageContainer>
        <PageHeader title={upper} icon={<Flag aria-hidden="true" />} actions={picker} />
        <div className="flex flex-col gap-3" aria-busy="true">
          <Skeleton className="h-32 w-full" />
          <Skeleton className="h-48 w-full" />
        </div>
      </PageContainer>
    );
  }
  if (profile.isError) {
    const error = profile.error instanceof ApiError ? profile.error : undefined;
    return (
      <PageContainer>
        <PageHeader title={upper} icon={<Flag aria-hidden="true" />} />
        <ErrorState
          title={error?.status === 404 ? "Unknown country code" : "Profile could not be loaded"}
          description={
            error?.status === 404 ? `"${upper}" is not an ISO 3166-1 country code.` : error?.message
          }
          reference={error?.requestId}
          action={
            <Button size="sm" asChild>
              <Link to="/countries">All countries</Link>
            </Button>
          }
        />
      </PageContainer>
    );
  }

  const data = profile.data;
  return (
    <PageContainer>
      <PageHeader
        title={data.country.name}
        icon={<Flag aria-hidden="true" />}
        description={`${data.country.code} · ${data.country.alpha3}. ${windowLabel(days)}, built from stored events at ${formatDateTime(data.generated_at)}.`}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Button size="sm" variant="secondary" asChild>
              <Link to={`/countries/compare?codes=${data.country.code}&days=${String(days)}`}>
                Compare
              </Link>
            </Button>
            {picker}
          </div>
        }
      />
      <Overview data={data} />
      <CountryRiskCard code={data.country.code} />
      <Card>
        <CardHeader>
          <CardHeading>
            <CardTitle>Timeline</CardTitle>
            <CardDescription>
              Events in {data.country.name} per day, {windowLabel(days).toLowerCase()}.
            </CardDescription>
          </CardHeading>
        </CardHeader>
        <CardContent>
          {data.overview.total_events === 0 ? (
            <EmptyState density="compact" kind="empty" title="No events in this period" />
          ) : (
            <TimelineChart timeline={data.timeline} />
          )}
        </CardContent>
      </Card>
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        {data.sections.map((section) => (
          <SectionCard key={section.key} section={section} />
        ))}
      </div>
      <Related data={data} days={days} />
    </PageContainer>
  );
}

function Overview({ data }: { data: CountryProfile }) {
  const o = data.overview;
  return (
    <Card>
      <CardHeader>
        <CardHeading>
          <CardTitle>Overview</CardTitle>
          <CardDescription>Counts of stored events located in this country.</CardDescription>
        </CardHeading>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        <dl className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <div>
            <dt className="type-small text-foreground-muted">Events</dt>
            <dd className="text-2xl font-semibold text-foreground">{o.total_events}</dd>
          </div>
          <div>
            <dt className="type-small text-foreground-muted">First event in period</dt>
            <dd className="text-sm text-foreground">
              {o.first_event_at ? formatDateTime(o.first_event_at) : "None"}
            </dd>
          </div>
          <div>
            <dt className="type-small text-foreground-muted">Last updated</dt>
            <dd className="text-sm text-foreground">
              {o.last_updated_at ? formatDateTime(o.last_updated_at) : "Never"}
            </dd>
          </div>
        </dl>
        {o.by_category.length > 0 ? (
          <ul className="flex flex-wrap gap-1" aria-label="Events by category">
            {o.by_category.map((c) => (
              <li key={c.category}>
                <Badge tone="neutral">
                  {categoryName(c.category)}: {c.events}
                </Badge>
              </li>
            ))}
          </ul>
        ) : null}
        <div>
          <h3 className="type-small font-medium text-foreground-muted">Not available</h3>
          <ul className="mt-1 flex flex-col gap-1 pl-4 type-small text-foreground-muted">
            {o.unavailable.map((fact) => (
              <li key={fact} className="list-disc">
                {fact}
              </li>
            ))}
          </ul>
        </div>
      </CardContent>
    </Card>
  );
}

function SectionCard({ section }: { section: ProfileSection }) {
  const status = SECTION_STATUS[section.status] ?? {
    label: section.status,
    tone: "outline" as const,
  };
  const headingId = `section-${section.key}`;
  return (
    <Card aria-labelledby={headingId}>
      <CardHeader>
        <CardHeading>
          <CardTitle id={headingId}>{section.title}</CardTitle>
          <CardDescription>
            {section.categories.length > 0
              ? section.categories.map(categoryName).join(", ")
              : "All categories"}
          </CardDescription>
        </CardHeading>
        <Badge tone={status.tone}>{status.label}</Badge>
      </CardHeader>
      <CardContent className="flex flex-col gap-2">
        {section.note ? <p className="type-small text-foreground-muted">{section.note}</p> : null}
        {section.status === "available" ? (
          <>
            <p className="type-small text-foreground-subtle">
              {section.event_count} {section.event_count === 1 ? "event" : "events"}
              {section.last_updated_at
                ? `, last updated ${formatDateTime(section.last_updated_at)}`
                : ""}
              {section.events.length < section.event_count
                ? `. Showing the latest ${String(section.events.length)}.`
                : "."}
            </p>
            <ul className="flex flex-col gap-2" aria-label={`${section.title} events`}>
              {section.events.map((event) => (
                <EventRow key={event.event_id} event={event} />
              ))}
            </ul>
          </>
        ) : null}
      </CardContent>
    </Card>
  );
}

function EventRow({ event }: { event: ProfileEvent }) {
  return (
    <li className="flex flex-col gap-1 rounded-md border border-border bg-surface-1 p-2">
      <div className="flex flex-wrap items-center gap-2">
        {isSeverityLevel(event.severity_level) ? (
          <SeverityBadge level={event.severity_level} />
        ) : null}
        <Badge tone="outline" size="sm">
          {categoryName(event.category)}
        </Badge>
        <span className="text-sm font-medium text-foreground">{event.title}</span>
      </div>
      <p className="type-small text-foreground-subtle">
        Occurred {formatDateTime(event.occurred_at)}
        {event.place_name ? ` · ${event.place_name}` : ""} · Last seen{" "}
        {formatDateTime(event.last_seen_at)}
      </p>
      {event.sources.length > 0 ? (
        <ul className="flex flex-col gap-1" aria-label="Sources">
          {event.sources.map((source, i) => {
            const url = safeExternalUrl(source.source_url);
            return (
              <li key={i} className="type-small text-foreground-muted">
                <span className="text-foreground">{source.source_name}</span>
                {url ? (
                  <>
                    {" "}
                    <a
                      href={url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1 text-accent hover:underline focus-visible:focus-ring"
                    >
                      Open
                      <ExternalLink aria-hidden="true" className="size-3" />
                      <span className="sr-only">(opens in a new tab)</span>
                    </a>
                  </>
                ) : null}
                {` · Retrieved ${formatDateTime(source.fetched_at)}`}
                {source.attribution ? ` · ${source.attribution}` : ""}
                {source.license ? ` · ${source.license}` : ""}
              </li>
            );
          })}
        </ul>
      ) : (
        <p className="type-small text-foreground-subtle">No source record stored.</p>
      )}
      <div className="flex flex-wrap gap-2">
        <EvidenceDrawer eventId={event.event_id} />
        <CorrelationsDrawer eventId={event.event_id} />
        <Button size="sm" variant="ghost" asChild>
          <Link to={`/impact-graph?node=event:${event.event_id}`}>Impact graph</Link>
        </Button>
      </div>
    </li>
  );
}

function Related({ data, days }: { data: CountryProfile; days: number }) {
  return (
    <Card>
      <CardHeader>
        <CardHeading>
          <CardTitle>Related countries and organizations</CardTitle>
          <CardDescription>
            Named together with {data.country.name} in the same stored events. Co-occurrence only:
            it does not say how they are related.
          </CardDescription>
        </CardHeading>
      </CardHeader>
      <CardContent className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <section aria-label="Related countries">
          <h3 className="type-small font-medium text-foreground-muted">Countries</h3>
          {data.related_countries.length === 0 ? (
            <p className="type-small text-foreground-subtle">None in this period.</p>
          ) : (
            <ul className="mt-1 flex flex-col gap-1">
              {data.related_countries.map((c) => (
                <li key={c.code} className="text-sm">
                  <Link
                    to={`/countries/${c.code}?days=${String(days)}`}
                    className="text-accent hover:underline focus-visible:focus-ring"
                  >
                    {c.name}
                  </Link>{" "}
                  <span className="type-small text-foreground-subtle">
                    {c.shared_events} shared {c.shared_events === 1 ? "event" : "events"}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </section>
        <section aria-label="Related organizations">
          <h3 className="type-small font-medium text-foreground-muted">Organizations</h3>
          {data.related_organizations.length === 0 ? (
            <p className="type-small text-foreground-subtle">None in this period.</p>
          ) : (
            <ul className="mt-1 flex flex-col gap-1">
              {data.related_organizations.map((o) => (
                <li key={o.name} className="text-sm text-foreground">
                  {o.name}{" "}
                  <span className="type-small text-foreground-subtle">
                    {o.events} {o.events === 1 ? "event" : "events"}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </section>
      </CardContent>
    </Card>
  );
}
