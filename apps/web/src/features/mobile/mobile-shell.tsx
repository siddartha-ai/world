import { Bell, Bookmark, Globe2, Landmark, Monitor, Newspaper, Search } from "lucide-react";
import { Suspense, useEffect, useRef } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router";
import { LoadingState } from "@/components/ui/states";
import { useWatchlists } from "@/features/overview";
import { useDeriveSystemAlerts } from "./system-alerts";
import { useWatchlistAlerts } from "./api";
import { useAlertNotifier, useDeviceNotifications } from "./notifications";
import { useSeen } from "./use-seen";

const TABS = [
  { to: "/m", label: "Feed", icon: Newspaper, end: true },
  { to: "/m/map", label: "Map", icon: Globe2, end: false },
  { to: "/m/countries", label: "Countries", icon: Landmark, end: false },
  { to: "/m/saved", label: "Saved", icon: Bookmark, end: false },
  { to: "/m/search", label: "Search", icon: Search, end: false },
] as const;

/** Desktop pages that match a mobile page, for the "desktop view" link. */
function desktopPath(pathname: string): string {
  const event = /^\/m\/events\/([^/]+)$/.exec(pathname);
  if (event?.[1]) return `/events/${event[1]}`;
  const country = /^\/m\/countries\/([A-Za-z]{2})$/.exec(pathname);
  if (country?.[1]) return `/countries/${country[1].toUpperCase()}`;
  if (pathname.startsWith("/m/countries")) return "/countries";
  if (pathname.startsWith("/m/search")) return "/live";
  return "/";
}

/**
 * The mobile companion's frame: a slim top bar (alerts, desktop view), one
 * page at a time, and a bottom tab bar within thumb reach. It is a separate
 * layout from the desktop AppShell, not a shrunken copy of it.
 */
export function MobileShell() {
  const location = useLocation();
  const mainRef = useRef<HTMLElement>(null);
  const { lists } = useWatchlists();
  const { seen } = useSeen();
  const notifications = useDeviceNotifications();
  const alerts = useWatchlistAlerts(lists, seen, { background: notifications.enabled });
  useAlertNotifier(alerts, notifications.enabled);
  const system = useDeriveSystemAlerts();
  const unread =
    alerts.filter((a) => a.count > 0).length + system.filter((n) => n.level !== "info").length;

  const firstRender = useRef(true);
  useEffect(() => {
    if (firstRender.current) {
      firstRender.current = false;
      return;
    }
    mainRef.current?.focus({ preventScroll: true });
    mainRef.current?.scrollTo({ top: 0 });
  }, [location.pathname]);

  return (
    <div className="flex h-dvh flex-col overflow-hidden bg-background text-foreground">
      <a
        href="#mobile-main"
        className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded-md focus:bg-overlay focus:px-3 focus:py-2 focus:text-sm focus:text-foreground focus:focus-ring"
      >
        Skip to content
      </a>
      <header className="flex h-12 shrink-0 items-center gap-1 border-b border-border-subtle bg-surface-1 px-2 pt-[env(safe-area-inset-top)]">
        <Link
          to="/m"
          className="flex min-h-11 items-center gap-2 rounded-md px-2 focus-visible:focus-ring"
        >
          <svg viewBox="0 0 16 16" aria-hidden="true" className="size-4 text-accent">
            <circle cx="8" cy="8" r="6.5" fill="none" stroke="currentColor" strokeWidth="1.5" />
            <ellipse cx="8" cy="8" rx="2.75" ry="6.5" fill="none" stroke="currentColor" />
            <path d="M1.5 8h13" stroke="currentColor" />
          </svg>
          <span className="type-label text-foreground">WorldNexus</span>
        </Link>
        <div className="flex-1" />
        <Link
          to={`/m/alerts`}
          aria-label={unread > 0 ? `Alerts, ${String(unread)} need attention` : "Alerts"}
          className="relative flex size-11 items-center justify-center rounded-md text-foreground-muted hover:bg-surface-3 hover:text-foreground focus-visible:focus-ring"
        >
          <Bell aria-hidden="true" className="size-5" />
          {unread > 0 ? (
            <span
              aria-hidden="true"
              className="absolute top-1.5 right-1.5 flex min-w-4 items-center justify-center rounded-full bg-danger-solid px-1 text-xs leading-4 font-semibold text-danger-solid-foreground"
            >
              {unread > 9 ? "9+" : unread}
            </span>
          ) : null}
        </Link>
        <Link
          to={desktopPath(location.pathname)}
          aria-label="Desktop view"
          className="flex size-11 items-center justify-center rounded-md text-foreground-muted hover:bg-surface-3 hover:text-foreground focus-visible:focus-ring"
        >
          <Monitor aria-hidden="true" className="size-5" />
        </Link>
      </header>

      <main
        id="mobile-main"
        ref={mainRef}
        tabIndex={-1}
        className="min-h-0 flex-1 overflow-y-auto overscroll-contain focus:outline-none"
      >
        <Suspense fallback={<LoadingState label="Loading…" className="h-full" />}>
          <Outlet />
        </Suspense>
      </main>

      <nav
        aria-label="Mobile sections"
        className="shrink-0 border-t border-border-subtle bg-surface-1 pb-[env(safe-area-inset-bottom)]"
      >
        <ul className="grid grid-cols-5">
          {TABS.map(({ to, label, icon: Icon, end }) => (
            <li key={to}>
              <NavLink
                to={to}
                end={end}
                className={({ isActive }) =>
                  [
                    "flex min-h-14 flex-col items-center justify-center gap-0.5 text-xs font-medium focus-visible:focus-ring",
                    isActive ? "text-accent" : "text-foreground-muted hover:text-foreground",
                  ].join(" ")
                }
              >
                <Icon aria-hidden="true" className="size-5" />
                {label}
              </NavLink>
            </li>
          ))}
        </ul>
      </nav>
    </div>
  );
}
