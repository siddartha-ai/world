import { useCallback, useEffect, useRef, useState } from "react";
import { createLocalStore, useLocalStore } from "@/lib/local-store";
import { countLabel, NOTIFY_STORAGE_KEY } from "./alerts";
import type { WatchlistAlert } from "./api";

/*
 * Optional device notifications for watchlist alerts, through the browser's
 * Notification API. They only fire while WorldNexus is open (a tab or an
 * installed page): there is no push server, so a closed app gets nothing.
 */

export type NotificationSupport = NotificationPermission | "unsupported" | "insecure";

const store = createLocalStore(NOTIFY_STORAGE_KEY, (raw) => raw === "true");
const WORKER_URL = "/notification-sw.js";

/** Registers the notification worker (no caching, no fetch handling) where supported. */
async function notificationWorker(): Promise<ServiceWorkerRegistration | null> {
  if (!("serviceWorker" in navigator)) return null;
  try {
    return await navigator.serviceWorker.register(WORKER_URL, { scope: "/m/" });
  } catch {
    return null;
  }
}

async function show(body: string, tag: string) {
  const options = { body, tag };
  const registration = await notificationWorker();
  if (registration) {
    await registration.showNotification("WorldNexus watchlist", options);
    return;
  }
  new window.Notification("WorldNexus watchlist", options);
}

function currentSupport(): NotificationSupport {
  if (typeof window === "undefined" || !("Notification" in window)) return "unsupported";
  // Browsers refuse notifications on plain HTTP pages, such as a LAN address.
  return window.isSecureContext ? window.Notification.permission : "insecure";
}

export function useDeviceNotifications() {
  const wanted = useLocalStore(store);
  const [support, setSupport] = useState(currentSupport);
  const enable = useCallback(async () => {
    if (!("Notification" in window)) return;
    const permission = await window.Notification.requestPermission();
    setSupport(permission);
    store.set(() => permission === "granted");
    if (permission === "granted") await notificationWorker();
  }, []);
  const disable = useCallback(() => {
    store.set(() => false);
  }, []);
  return { support, enabled: wanted && support === "granted", enable, disable };
}

/**
 * Lists whose new-event count grew since the last check, as notification texts.
 * The first observation of a list only sets its baseline.
 */
export function newAlertMessages(
  alerts: readonly WatchlistAlert[],
  previous: Map<string, number>,
): { id: string; body: string }[] {
  const messages: { id: string; body: string }[] = [];
  for (const alert of alerts) {
    if (alert.status !== "success") continue;
    const before = previous.get(alert.list.id);
    previous.set(alert.list.id, alert.count);
    if (before !== undefined && alert.count > before) {
      messages.push({
        id: alert.list.id,
        body: `${countLabel(alert.count, alert.more)} new events in "${alert.list.name}"`,
      });
    }
  }
  return messages;
}

/** Shows a device notification when a watchlist gets new events while the app is open. */
export function useAlertNotifier(alerts: readonly WatchlistAlert[], enabled: boolean) {
  const previous = useRef(new Map<string, number>());
  useEffect(() => {
    const messages = newAlertMessages(alerts, previous.current);
    if (!enabled) return;
    for (const message of messages) {
      show(message.body, message.id).catch(() => {
        // Blocked by the browser after all: the alerts page still lists it.
      });
    }
  }, [alerts, enabled]);
}
