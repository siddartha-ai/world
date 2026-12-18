import { Bell, CircleAlert, Info, TriangleAlert, type LucideIcon } from "lucide-react";
import { useMemo } from "react";
import { Link } from "react-router";
import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { EmptyState, LoadingState } from "@/components/ui/states";
import {
  deriveNotifications,
  useProviders,
  useReadiness,
  type NotificationLevel,
} from "@/features/system-status";
import { formatDateTime } from "@/lib/format";
import { cn } from "@/lib/utils";

const LEVEL_ICON: Record<NotificationLevel, LucideIcon> = {
  danger: CircleAlert,
  warning: TriangleAlert,
  info: Info,
};
const LEVEL_TEXT: Record<NotificationLevel, string> = {
  danger: "text-danger",
  warning: "text-warning",
  info: "text-info",
};
const LEVEL_LABEL: Record<NotificationLevel, string> = {
  danger: "Problem",
  warning: "Warning",
  info: "Information",
};

/**
 * System notifications: the API's readiness and each enabled data provider's
 * health, polled from the API. Alerts about events themselves need saved
 * watchlists on the server and are not built yet.
 */
export function NotificationPanel() {
  const readiness = useReadiness();
  const providers = useProviders();
  const items = useMemo(
    () =>
      deriveNotifications({
        readiness: readiness.data,
        readinessFailed: readiness.isError,
        providers: providers.data,
      }),
    [readiness.data, readiness.isError, providers.data],
  );
  const urgent = items.filter((i) => i.level !== "info").length;
  const loading = readiness.isPending || providers.isPending;

  return (
    <Popover>
      <PopoverTrigger asChild>
        <Button
          variant="ghost"
          size="icon-sm"
          aria-label={
            urgent > 0 ? `Notifications: ${String(urgent)} need attention` : "Notifications"
          }
          className="relative"
        >
          <Bell aria-hidden="true" />
          {urgent > 0 ? (
            <span
              aria-hidden="true"
              className="absolute -top-0.5 -right-0.5 flex h-3.5 min-w-3.5 items-center justify-center rounded-sm bg-danger-solid px-0.5 text-2xs leading-none font-semibold text-danger-solid-foreground"
            >
              {urgent > 9 ? "9+" : urgent}
            </span>
          ) : null}
        </Button>
      </PopoverTrigger>
      <PopoverContent className="w-80" aria-label="Notifications">
        <div className="flex items-center justify-between border-b border-border-subtle px-3 py-2">
          <h2 className="type-title">Notifications</h2>
          <Link
            to="/developers"
            className="type-small text-accent underline-offset-2 hover:underline focus-visible:focus-ring"
          >
            System status
          </Link>
        </div>
        <div className="min-h-0 flex-1 overflow-y-auto">
          {loading ? (
            <LoadingState density="compact" label="Checking system status…" />
          ) : items.length === 0 ? (
            <EmptyState
              density="compact"
              title="Nothing needs attention"
              description="The API is ready and every enabled data provider is healthy."
            />
          ) : (
            <ul className="divide-y divide-border-subtle">
              {items.map((item) => {
                const Icon = LEVEL_ICON[item.level];
                return (
                  <li key={item.id} className="flex gap-2.5 px-3 py-2.5">
                    <Icon
                      aria-hidden="true"
                      className={cn("mt-0.5 size-4 shrink-0", LEVEL_TEXT[item.level])}
                    />
                    <div className="flex min-w-0 flex-col gap-0.5">
                      <p className="text-sm font-medium text-foreground">
                        <span className="sr-only">{LEVEL_LABEL[item.level]}: </span>
                        {item.title}
                      </p>
                      <p className="type-small break-words text-foreground-muted">{item.detail}</p>
                      {item.at ? (
                        <p className="type-data text-foreground-subtle">
                          {formatDateTime(item.at)}
                        </p>
                      ) : null}
                    </div>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
        <p className="border-t border-border-subtle px-3 py-2 type-small text-foreground-subtle">
          Shows system and data-source status. Alerts on events are not built yet.
        </p>
      </PopoverContent>
    </Popover>
  );
}
