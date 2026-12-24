import { BellOff, BellRing, CircleAlert, Info, TriangleAlert } from "lucide-react";
import { Link } from "react-router";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/states";
import type { NotificationLevel } from "@/features/system-status";
import { useWatchlists } from "@/features/overview";
import { cn } from "@/lib/utils";
import { countLabel } from "./alerts";
import { useWatchlistAlerts } from "./api";
import { useDocumentTitle } from "@/lib/use-document-title";
import { useDeviceNotifications } from "./notifications";
import { useDeriveSystemAlerts } from "./system-alerts";
import { useSeen } from "./use-seen";
import { MobileHeading, MobilePage } from "./ui";

const LEVEL_ICON = { danger: CircleAlert, warning: TriangleAlert, info: Info } as const;
const LEVEL_TEXT: Record<NotificationLevel, string> = {
  danger: "text-danger",
  warning: "text-warning",
  info: "text-info",
};
const LEVEL_LABEL: Record<NotificationLevel, string> = {
  danger: "Problem",
  warning: "Warning",
  info: "Info",
};

/**
 * Alerts: new events in saved watchlists since they were last opened on this
 * device, and the system's own notifications (API readiness, provider health).
 */
export function MobileAlertsPage() {
  useDocumentTitle("Alerts");
  const { lists } = useWatchlists();
  const { seen, mark } = useSeen();
  const alerts = useWatchlistAlerts(lists, seen);
  const system = useDeriveSystemAlerts();
  const ids = lists.map((l) => l.id);
  const withNew = alerts.filter((a) => a.status === "success" && a.count > 0);

  return (
    <MobilePage>
      <MobileHeading
        title="Alerts"
        description="Checked every five minutes while WorldNexus is open."
      />

      <section aria-labelledby="watchlist-alerts" className="flex flex-col gap-2">
        <div className="flex items-center justify-between gap-2">
          <h2 id="watchlist-alerts" className="type-heading text-foreground">
            Watchlists
          </h2>
          {withNew.length > 0 ? (
            <Button
              variant="ghost"
              className="min-h-11"
              onClick={() => {
                mark(ids, ids);
              }}
            >
              Mark all as seen
            </Button>
          ) : null}
        </div>
        {lists.length === 0 ? (
          <EmptyState
            kind="empty"
            density="compact"
            title="No watchlists to watch"
            description={
              <>
                Save filters on the{" "}
                <Link to="/m" className="text-accent underline">
                  feed
                </Link>{" "}
                to get alerts for them.
              </>
            }
          />
        ) : withNew.length === 0 ? (
          <EmptyState
            kind="empty"
            density="compact"
            title="Nothing new"
            description="No new events in your watchlists since you last opened them."
          />
        ) : (
          <ul className="flex flex-col gap-2">
            {withNew.map(({ list, count, more, newestTitle }) => (
              <li key={list.id}>
                <Link
                  to={{ pathname: "/m", search: list.search ? `?${list.search}` : "" }}
                  onClick={() => {
                    mark([list.id], ids);
                  }}
                  className="flex flex-col gap-1 rounded-lg border border-border-subtle bg-surface-1 p-3 focus-visible:focus-ring active:bg-surface-2"
                >
                  <span className="font-medium text-foreground">
                    {countLabel(count, more)} new in {list.name}
                  </span>
                  {newestTitle ? (
                    <span className="line-clamp-2 text-sm break-words text-foreground-muted">
                      Latest: {newestTitle}
                    </span>
                  ) : null}
                </Link>
              </li>
            ))}
          </ul>
        )}
      </section>

      <DeviceNotifications hasWatchlists={lists.length > 0} />

      <section aria-labelledby="system-alerts" className="flex flex-col gap-2">
        <h2 id="system-alerts" className="type-heading text-foreground">
          System
        </h2>
        {system.length === 0 ? (
          <EmptyState kind="empty" density="compact" title="All systems reporting normally" />
        ) : (
          <ul className="flex flex-col gap-2">
            {system.map((n) => {
              const Icon = LEVEL_ICON[n.level];
              return (
                <li
                  key={n.id}
                  className="flex gap-3 rounded-lg border border-border-subtle bg-surface-1 p-3"
                >
                  <Icon
                    aria-hidden="true"
                    className={cn("mt-0.5 size-4 shrink-0", LEVEL_TEXT[n.level])}
                  />
                  <div className="flex flex-col gap-0.5">
                    <p className="font-medium text-foreground">
                      <span className="sr-only">{LEVEL_LABEL[n.level]}: </span>
                      {n.title}
                    </p>
                    <p className="text-sm text-foreground-muted">{n.detail}</p>
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </section>
    </MobilePage>
  );
}

function DeviceNotifications({ hasWatchlists }: { hasWatchlists: boolean }) {
  const { support, enabled, enable, disable } = useDeviceNotifications();
  return (
    <section
      aria-labelledby="device-notifications"
      className="flex flex-col gap-2 rounded-lg border border-border-subtle bg-surface-1 p-3"
    >
      <h2 id="device-notifications" className="type-heading text-foreground">
        Device notifications
      </h2>
      <p className="text-sm text-foreground-muted">
        Get a notification when a watchlist has new events. They only arrive while WorldNexus is
        open in a tab: there is no push server, so a closed app stays silent.
      </p>
      {support === "unsupported" ? (
        <p className="text-sm text-foreground-muted">
          This browser does not support notifications.
        </p>
      ) : support === "insecure" ? (
        <p className="text-sm text-foreground-muted">
          Browsers only allow notifications over HTTPS or on localhost, and this page was opened
          over plain HTTP.
        </p>
      ) : support === "denied" ? (
        <p className="text-sm text-foreground-muted">
          Notifications are blocked for this site. Allow them in the browser&apos;s site settings to
          turn them on.
        </p>
      ) : enabled ? (
        <Button variant="outline" className="min-h-11" onClick={disable}>
          <BellOff aria-hidden="true" />
          Turn off notifications
        </Button>
      ) : (
        <Button
          className="min-h-11"
          disabled={!hasWatchlists}
          onClick={() => {
            void enable();
          }}
        >
          <BellRing aria-hidden="true" />
          Turn on notifications
        </Button>
      )}
    </section>
  );
}
