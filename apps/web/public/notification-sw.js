/*
 * WorldNexus notification worker (docs/frontend/mobile.md, ADR-0040).
 *
 * Its only job is to show watchlist notifications and open the alerts page
 * when one is tapped: some mobile browsers only allow notifications from a
 * service worker. It caches nothing, intercepts no requests and receives no
 * push messages.
 */

/* global self */

self.addEventListener("install", () => {
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(self.clients.claim());
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const target = new URL("/m/alerts", self.location.origin).href;
  event.waitUntil(
    self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((windows) => {
      for (const client of windows) {
        if (new URL(client.url).origin === self.location.origin && "focus" in client) {
          return client.navigate(target).then((c) => (c ?? client).focus());
        }
      }
      return self.clients.openWindow(target);
    }),
  );
});
