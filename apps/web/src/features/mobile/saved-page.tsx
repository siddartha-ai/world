import { ChevronRight, Trash2 } from "lucide-react";
import { Link } from "react-router";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/states";
import { useCategories } from "@/features/events";
import { useWatchlists } from "@/features/overview";
import { countLabel } from "./alerts";
import { useWatchlistAlerts } from "./api";
import { useDocumentTitle } from "@/lib/use-document-title";
import { describeSearch } from "./filters";
import { useSeen } from "./use-seen";
import { MobileHeading, MobilePage } from "./ui";

/** Saved watchlists, shared with the desktop overview through this browser's storage. */
export function MobileSavedPage() {
  useDocumentTitle("Saved");
  const { lists, remove } = useWatchlists();
  const { seen, mark } = useSeen();
  const alerts = useWatchlistAlerts(lists, seen);
  const categories = useCategories();
  const nameOf = (slug: string) => categories.data?.find((c) => c.slug === slug)?.name ?? slug;
  const ids = lists.map((l) => l.id);

  return (
    <MobilePage>
      <MobileHeading
        title="Saved watchlists"
        description="Saved on this device and shared with the desktop overview. No account needed."
      />
      {lists.length === 0 ? (
        <EmptyState
          kind="empty"
          title="No watchlists yet"
          description="Open Filters on the feed and save them, or tap Watch on a country."
          action={
            <Button asChild variant="secondary" className="min-h-11">
              <Link to="/m">Go to the feed</Link>
            </Button>
          }
        />
      ) : (
        <ul aria-label="Watchlists" className="flex flex-col gap-2">
          {alerts.map(({ list, count, more, status }) => (
            <li
              key={list.id}
              className="flex items-stretch gap-1 rounded-lg border border-border-subtle bg-surface-1"
            >
              <Link
                to={{ pathname: "/m", search: list.search ? `?${list.search}` : "" }}
                onClick={() => {
                  mark([list.id], ids);
                }}
                className="flex min-h-14 min-w-0 flex-1 items-center gap-2 rounded-l-lg px-3 py-2 focus-visible:focus-ring active:bg-surface-2"
              >
                <span className="flex min-w-0 flex-1 flex-col">
                  <span className="truncate font-medium text-foreground">{list.name}</span>
                  <span className="truncate text-xs text-foreground-muted">
                    {describeSearch(list.search, nameOf)}
                  </span>
                </span>
                {status === "success" && count > 0 ? (
                  <Badge tone="accent">{countLabel(count, more)} new</Badge>
                ) : null}
                <ChevronRight aria-hidden="true" className="size-4 text-foreground-subtle" />
              </Link>
              <Button
                variant="ghost"
                size="icon"
                className="size-14 rounded-l-none"
                aria-label={`Remove ${list.name}`}
                onClick={() => {
                  remove(list.id);
                }}
              >
                <Trash2 aria-hidden="true" />
              </Button>
            </li>
          ))}
        </ul>
      )}
    </MobilePage>
  );
}
