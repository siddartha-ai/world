import { useEffect, useRef } from "react";
import { useNavigate } from "react-router";
import { newAlertMessages, useSeen, useWatchlistAlerts } from "@/features/mobile";
import { useWatchlists } from "@/features/overview";
import type { DesktopBridge } from "@/lib/desktop";

/*
 * Runs inside the desktop app only: opens pages that a notification click asks
 * for, and sends a native notification when a saved watchlist gets new events
 * (the same checks as the mobile alerts, refreshed in the background). The
 * desktop shell drops notifications when they are turned off in its settings.
 */
export function DesktopIntegration({ bridge }: { bridge: DesktopBridge }) {
  const navigate = useNavigate();
  const { lists } = useWatchlists();
  const { seen, mark } = useSeen();
  const alerts = useWatchlistAlerts(lists, seen, { background: true });
  const previous = useRef(new Map<string, number>());
  // Which list a notification path belongs to, so opening it marks the list seen.
  const pathLists = useRef(new Map<string, string>());

  useEffect(
    () =>
      bridge.onNavigate((path) => {
        const listId = pathLists.current.get(path);
        if (listId) {
          mark(
            [listId],
            lists.map((l) => l.id),
          );
        }
        void navigate(path);
      }),
    [bridge, navigate, mark, lists],
  );

  useEffect(() => {
    for (const message of newAlertMessages(alerts, previous.current)) {
      const list = lists.find((l) => l.id === message.id);
      if (!list) continue;
      const path = list.search ? `/?${list.search}` : "/";
      pathLists.current.set(path, list.id);
      bridge.notify({ title: "WorldNexus watchlist", body: message.body, path }).catch(() => {
        // The overview still shows the watchlist; a failed notification loses nothing.
      });
    }
  }, [alerts, lists, bridge]);

  return null;
}
