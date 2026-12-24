import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";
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
import { Button } from "@/components/ui/button";
import { SeverityBadge } from "@/components/severity";
import { ApiError } from "@/lib/api";
import { formatRelative } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { EventPage } from "./api";
import { groupByArticle, moreFromArticle } from "./article-groups";
import { categoryDotClass } from "./category-style";
import { eventHeadline, formatOccurred } from "./news";

interface EventFeedProps {
  title: string;
  icon: LucideIcon;
  page: EventPage | undefined;
  /** Rows to show; events from the same news article share one. */
  rows?: number;
  loading: boolean;
  error: unknown;
  onRetry: () => void;
  onSelect: (id: string) => void;
  selectedId: string | null;
  /** Shown when the query succeeded with no events. */
  emptyTitle: string;
  emptyDescription?: ReactNode;
  /** Extra line under each title, e.g. a magnitude. */
  detail?: (item: EventPage["items"][number]) => ReactNode;
}

/**
 * A compact, independently loaded list of events. Each feed fetches on its
 * own, so one failing query (or one provider being down) leaves the others working.
 */
export function EventFeed({
  title,
  icon: Icon,
  page,
  rows,
  loading,
  error,
  onRetry,
  onSelect,
  selectedId,
  emptyTitle,
  emptyDescription,
  detail,
}: EventFeedProps) {
  const groups = groupByArticle(page?.items ?? []).slice(0, rows);
  return (
    <Card>
      <CardHeader>
        <CardHeading>
          <CardTitle className="flex items-center gap-1.5">
            <Icon aria-hidden="true" className="size-4 text-foreground-subtle" />
            {title}
          </CardTitle>
        </CardHeading>
        {error && page ? (
          <CardActions>
            <span className="type-small text-warning">Not refreshed</span>
          </CardActions>
        ) : null}
      </CardHeader>
      <CardContent className="p-0">
        {page ? (
          groups.length === 0 ? (
            <EmptyState density="compact" title={emptyTitle} description={emptyDescription} />
          ) : (
            <ul className="divide-y divide-border-subtle">
              {groups.map((group) => {
                const item = group.event;
                const more = moreFromArticle(group);
                const selected = selectedId !== null && group.ids.includes(selectedId);
                return (
                  <li key={item.id}>
                    <button
                      type="button"
                      onClick={() => {
                        onSelect(item.id);
                      }}
                      aria-current={selected ? "true" : undefined}
                      className={cn(
                        "flex w-full flex-col gap-0.5 px-3 py-2 text-left hover:bg-surface-3 focus-visible:focus-ring",
                        selected && "bg-surface-3",
                      )}
                    >
                      <span className="flex items-start gap-1.5">
                        <span
                          aria-hidden="true"
                          className={cn(
                            "mt-1.5 size-2 shrink-0 rounded-xs",
                            categoryDotClass(item.category.slug),
                          )}
                        />
                        <span className="line-clamp-2 type-body break-words text-foreground">
                          {eventHeadline(item)}
                        </span>
                      </span>
                      {detail ? <span className="pl-3.5">{detail(item)}</span> : null}
                      <span className="flex flex-wrap items-center gap-x-2 pl-3.5 type-small text-foreground-subtle">
                        <time dateTime={item.occurred_at} title={formatOccurred(item)}>
                          {item.occurred_on_day_only
                            ? formatOccurred(item)
                            : formatRelative(item.occurred_at)}
                        </time>
                        {item.source ? <span>{item.source.name}</span> : null}
                        <SeverityBadge level={item.severity.level} compact />
                      </span>
                      {more ? (
                        <span className="pl-3.5 type-small text-foreground-muted">{more}</span>
                      ) : null}
                    </button>
                  </li>
                );
              })}
            </ul>
          )
        ) : loading ? (
          <div className="flex flex-col gap-3 p-3" aria-label={`Loading ${title}`}>
            {[0, 1, 2].map((i) => (
              <Skeleton key={i} className="h-9 w-full" />
            ))}
          </div>
        ) : (
          <ErrorState
            density="compact"
            title={`${title} could not be loaded`}
            reference={error instanceof ApiError ? error.requestId : undefined}
            action={
              <Button size="xs" variant="outline" onClick={onRetry}>
                Retry
              </Button>
            }
          />
        )}
      </CardContent>
    </Card>
  );
}
