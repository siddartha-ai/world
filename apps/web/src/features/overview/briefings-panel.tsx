import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { FileText } from "lucide-react";
import { Link } from "react-router";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardActions,
  CardContent,
  CardHeader,
  CardHeading,
  CardTitle,
} from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { categoryDotClass, eventKeys, toQuery, type EventFilterParams } from "@/features/events";
import { api, ApiError, unwrap, type Schemas } from "@/lib/api";
import { formatDateTime, formatRelative } from "@/lib/format";
import { safeExternalUrl } from "@/lib/url";
import { cn } from "@/lib/utils";

type BriefingEvent = Schemas["BriefingEvent"];

const REFRESH_MS = 60_000;

/** The briefing for the dashboard's filters, refreshed with the other event data. */
function useBriefing(filters: EventFilterParams) {
  return useQuery({
    queryKey: [...eventKeys.all, "briefing", filters] as const,
    queryFn: ({ signal }) => {
      const { category, country, severity, start, end, bbox } = toQuery(filters);
      return unwrap(
        api.GET("/api/v1/analysis/briefing", {
          params: { query: { category, country, severity, start, end, bbox } },
          signal,
        }),
      );
    },
    refetchInterval: REFRESH_MS,
    placeholderData: keepPreviousData,
  });
}

interface BriefingsPanelProps {
  filters: EventFilterParams;
  selectedId: string | null;
  onSelect: (id: string) => void;
}

/**
 * The window's notable events, each with its stored summary and sources
 * (`GET /analysis/briefing`). The API orders them by stated facts and says how;
 * the panel repeats that instead of implying a judgement.
 */
export function BriefingsPanel({ filters, selectedId, onSelect }: BriefingsPanelProps) {
  const briefing = useBriefing(filters);
  const data = briefing.data;
  return (
    <Card>
      <CardHeader>
        <CardHeading>
          <CardTitle className="flex items-center gap-1.5">
            <FileText aria-hidden="true" className="size-4 text-foreground-subtle" />
            Intelligence briefings
          </CardTitle>
        </CardHeading>
        {briefing.isError && data ? (
          <CardActions>
            <span className="type-small text-warning">Not refreshed</span>
          </CardActions>
        ) : null}
      </CardHeader>
      <CardContent className="p-0">
        {data ? (
          data.events.length === 0 ? (
            <EmptyState
              density="compact"
              title="Nothing to brief"
              description="No stored event matches this period and these filters."
            />
          ) : (
            <>
              <p className="border-b border-border-subtle px-3 py-2 type-small text-foreground-muted">
                {data.overview.join(" ")}
              </p>
              <ol aria-label="Notable events" className="divide-y divide-border-subtle">
                {data.events.map((event) => (
                  <BriefingItem
                    key={event.event_id}
                    event={event}
                    selected={selectedId === event.event_id}
                    onSelect={onSelect}
                  />
                ))}
              </ol>
              {data.findings.length > 0 ? (
                <section
                  aria-labelledby="briefing-findings"
                  className="border-t border-border-subtle px-3 py-2"
                >
                  <h3 id="briefing-findings" className="type-small text-foreground-subtle">
                    From plugins
                  </h3>
                  <ul className="mt-1 flex flex-col gap-1.5">
                    {data.findings.map((finding) => (
                      <li
                        key={`${finding.plugin}/${finding.tool}/${finding.text}`}
                        className="flex flex-col"
                      >
                        <span className="type-body break-words text-foreground">
                          {finding.text}
                        </span>
                        <span className="type-small text-foreground-subtle">
                          {finding.title} · {finding.plugin}
                        </span>
                      </li>
                    ))}
                  </ul>
                </section>
              ) : null}
              <details className="border-t border-border-subtle px-3 py-2 type-small text-foreground-subtle">
                <summary className="cursor-pointer focus-visible:focus-ring">
                  How this is chosen
                </summary>
                <p className="mt-1">{data.method}</p>
                <ul className="mt-1 list-disc pl-4">
                  {data.limitations.map((line) => (
                    <li key={line}>{line}</li>
                  ))}
                </ul>
                <p className="mt-1">
                  For a question about these events, ask the{" "}
                  <Link
                    to="/ai-intelligence"
                    className="text-accent underline-offset-2 hover:underline"
                  >
                    AI analyst
                  </Link>
                  .
                </p>
              </details>
            </>
          )
        ) : briefing.isPending ? (
          <div className="flex flex-col gap-3 p-3" aria-label="Loading intelligence briefings">
            {[0, 1, 2].map((i) => (
              <Skeleton key={i} className="h-12 w-full" />
            ))}
          </div>
        ) : (
          <ErrorState
            density="compact"
            title="The briefing could not be loaded"
            reference={briefing.error instanceof ApiError ? briefing.error.requestId : undefined}
            action={
              <Button size="xs" variant="outline" onClick={() => void briefing.refetch()}>
                Retry
              </Button>
            }
          />
        )}
      </CardContent>
    </Card>
  );
}

function BriefingItem({
  event,
  selected,
  onSelect,
}: {
  event: BriefingEvent;
  selected: boolean;
  onSelect: (id: string) => void;
}) {
  return (
    <li className={cn("flex flex-col gap-0.5 px-3 py-2", selected && "bg-surface-3")}>
      <button
        type="button"
        onClick={() => {
          onSelect(event.event_id);
        }}
        aria-current={selected ? "true" : undefined}
        className="flex items-start gap-1.5 text-left hover:underline focus-visible:focus-ring"
      >
        <span
          aria-hidden="true"
          className={cn("mt-1.5 size-2 shrink-0 rounded-xs", categoryDotClass(event.category))}
        />
        {/* The stored summary opens with who reported what, so it stands in for the title. */}
        <span className="line-clamp-4 type-body break-words text-foreground">
          {event.summary?.text ?? event.title}
        </span>
      </button>
      <span className="flex flex-wrap items-center gap-x-2 pl-3.5 type-small text-foreground-subtle">
        {event.summary?.producer === "ai" ? <Badge>AI summary</Badge> : null}
        <span>{event.reason}</span>
        <time dateTime={event.occurred_at} title={formatDateTime(event.occurred_at)}>
          {formatRelative(event.occurred_at)}
        </time>
        {event.sources.map((source, i) => {
          const url = safeExternalUrl(source.source_url);
          return url ? (
            <a
              key={url}
              href={url}
              target="_blank"
              rel="noreferrer noopener"
              title={source.attribution}
              className="text-accent underline-offset-2 hover:underline"
            >
              {source.source_name}
            </a>
          ) : (
            <span key={`${source.source_name}-${String(i)}`} title={source.attribution}>
              {source.source_name}
            </span>
          );
        })}
      </span>
    </li>
  );
}
