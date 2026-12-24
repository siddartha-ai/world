import { ArrowLeft, Globe as GlobeIcon } from "lucide-react";
import { CopyLinkButton } from "./copy-link-button";
import { Link, useParams } from "react-router";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardHeading,
  CardTitle,
} from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";
import { SeverityBadge } from "@/components/severity";
import { CorrelationsPanel } from "@/features/correlations";
import { EvidencePanel } from "@/features/evidence";
import {
  eventHeadline,
  EventDetailView,
  formatOccurred,
  useEvent,
  useRelatedEvents,
} from "@/features/events";
import { PageContainer } from "@/features/shell";
import { ApiError } from "@/lib/api";
import { formatInteger } from "@/lib/format";
import { useDocumentTitle } from "@/lib/use-document-title";

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** One event on its own page: details, source records, related reports, evidence, correlations. */
export function EventPage() {
  const { eventId = "" } = useParams();
  const id = UUID.test(eventId) ? eventId.toLowerCase() : null;
  const event = useEvent(id);
  useDocumentTitle(event.data ? eventHeadline(event.data) : null);

  const back = (
    <Link
      to="/live"
      className="inline-flex items-center gap-1 type-small text-foreground-muted hover:text-foreground focus-visible:focus-ring"
    >
      <ArrowLeft aria-hidden="true" className="size-3.5" /> Live Intelligence
    </Link>
  );

  if (!id) {
    return (
      <PageContainer>
        {back}
        <EmptyState
          kind="no-results"
          title="This is not an event link"
          description="Event links end in an event id."
        />
      </PageContainer>
    );
  }
  if (event.isPending) {
    return (
      <PageContainer>
        {back}
        <LoadingState label="Loading event…" />
      </PageContainer>
    );
  }
  if (event.isError) {
    const notFound = event.error instanceof ApiError && event.error.status === 404;
    return (
      <PageContainer>
        {back}
        {notFound ? (
          <EmptyState
            kind="no-results"
            title="Event not found"
            description="It may have been removed by its source, or the link is wrong."
          />
        ) : (
          <ErrorState
            title="The event could not be loaded"
            reference={event.error instanceof ApiError ? event.error.requestId : undefined}
            action={
              <Button size="sm" variant="outline" onClick={() => void event.refetch()}>
                Retry
              </Button>
            }
          />
        )}
      </PageContainer>
    );
  }

  const data = event.data;
  return (
    <PageContainer>
      <div className="flex flex-wrap items-center justify-between gap-2">
        {back}
        <div className="flex flex-wrap items-center gap-2">
          <CopyLinkButton url={`${window.location.origin}/events/${data.id}`} />
          {data.location ? (
            <Button asChild size="sm" variant="outline">
              <Link to={`/?event=${data.id}`}>
                <GlobeIcon aria-hidden="true" /> Show on globe
              </Link>
            </Button>
          ) : null}
        </div>
      </div>
      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_22rem]">
        <Card>
          <CardContent className="p-4">
            <EventDetailView event={data} />
          </CardContent>
        </Card>
        <div className="flex flex-col gap-4">
          <RelatedReports eventId={data.id} />
          <Card>
            <CardHeader>
              <CardHeading>
                <CardTitle>Evidence and verification</CardTitle>
              </CardHeading>
            </CardHeader>
            <CardContent>
              <EvidencePanel eventId={data.id} />
            </CardContent>
          </Card>
        </div>
      </div>
      <Card>
        <CardHeader>
          <CardHeading>
            <CardTitle>Related events</CardTitle>
            <CardDescription>
              Different events linked to this one by the correlation engine, with the reason for
              each link.
            </CardDescription>
          </CardHeading>
        </CardHeader>
        <CardContent>
          <CorrelationsPanel eventId={data.id} />
        </CardContent>
      </Card>
    </PageContainer>
  );
}

function RelatedReports({ eventId }: { eventId: string }) {
  const related = useRelatedEvents(eventId);
  return (
    <Card>
      <CardHeader>
        <CardHeading>
          <CardTitle>Other reports of this event</CardTitle>
          <CardDescription>Grouped by deduplication; each keeps its own source.</CardDescription>
        </CardHeading>
      </CardHeader>
      <CardContent className="p-0">
        {related.isPending ? (
          <div className="p-3">
            <Skeleton className="h-9 w-full" />
          </div>
        ) : related.isError ? (
          <ErrorState
            density="compact"
            title="Related reports could not be loaded"
            action={
              <Button size="xs" variant="outline" onClick={() => void related.refetch()}>
                Retry
              </Button>
            }
          />
        ) : related.data.items.length === 0 ? (
          <p className="px-3 py-3 type-small text-foreground-muted">
            No other source has reported this event.
          </p>
        ) : (
          <>
            <p className="px-3 pt-2 type-small text-foreground-subtle">
              {formatInteger(related.data.report_count)} reports in this group
            </p>
            <ul className="divide-y divide-border-subtle">
              {related.data.items.map((item) => (
                <li key={item.id} className="flex flex-col gap-0.5 px-3 py-2">
                  <Link
                    to={`/events/${item.id}`}
                    className="line-clamp-2 type-body text-foreground hover:text-accent hover:underline focus-visible:focus-ring"
                  >
                    {eventHeadline(item)}
                  </Link>
                  <span className="flex flex-wrap items-center gap-x-2 type-small text-foreground-subtle">
                    <time dateTime={item.occurred_at}>{formatOccurred(item)}</time>
                    {item.source ? <span>{item.source.name}</span> : null}
                    <SeverityBadge level={item.severity.level} compact />
                  </span>
                </li>
              ))}
            </ul>
          </>
        )}
      </CardContent>
    </Card>
  );
}
