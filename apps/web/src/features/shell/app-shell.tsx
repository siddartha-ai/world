import { Menu, PanelLeftClose, PanelLeftOpen } from "lucide-react";
import { Suspense, useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { Link, Outlet, useLocation } from "react-router";
import { Button } from "@/components/ui/button";
import {
  Drawer,
  DrawerBody,
  DrawerContent,
  DrawerDescription,
  DrawerHeader,
  DrawerTitle,
} from "@/components/ui/drawer";
import { LoadingState } from "@/components/ui/states";
import { Tooltip } from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";
import { CountrySelector } from "./country-selector";
import { globalSearchString } from "./global-filters";
import { GlobalSearch, type SearchAction } from "./global-search";
import { MobileSuggestion } from "./mobile-suggestion";
import { NotificationPanel } from "./notification-panel";
import { PreferencesMenu } from "./preferences-menu";
import { sectionForPath, type Section } from "./section";
import { SectionNav } from "./section-nav";
import { TimeRangeSelector } from "./time-range-selector";

const SIDEBAR_KEY = "worldnexus.sidebar-collapsed";

function readCollapsed(): boolean {
  try {
    return window.localStorage.getItem(SIDEBAR_KEY) === "true";
  } catch {
    return false;
  }
}

interface AppShellProps {
  sections: readonly Section[];
  searchActions?: (query: string) => SearchAction[];
  /** Extra controls at the end of the top bar (the desktop app's settings link). */
  topBarActions?: ReactNode;
}

/**
 * The application frame: sidebar navigation (collapsible on desktop, icons
 * only on tablets, a drawer on phones), the top bar with search, global
 * filters, notifications and preferences, and the main content area where
 * routed pages render. On phone-width screens it also points to the mobile
 * companion at /m (docs/frontend/mobile.md).
 */
export function AppShell({ sections, searchActions, topBarActions }: AppShellProps) {
  const [collapsed, setCollapsed] = useState(readCollapsed);
  const [mobileOpen, setMobileOpen] = useState(false);
  const location = useLocation();
  const mainRef = useRef<HTMLElement>(null);
  const current = sectionForPath(sections, location.pathname);

  // A layout effect on every navigation, so a page that knows a better title (an event,
  // a country; useDocumentTitle) sets its own afterwards.
  useLayoutEffect(() => {
    document.title = current ? `${current.label} · WorldNexus` : "WorldNexus";
  }, [current, location.pathname]);

  // Move focus to the page on navigation so screen-reader users hear the change.
  const firstRender = useRef(true);
  useEffect(() => {
    if (firstRender.current) {
      firstRender.current = false;
      return;
    }
    mainRef.current?.focus({ preventScroll: true });
    mainRef.current?.scrollTo({ top: 0 });
  }, [location.pathname]);

  function toggleCollapsed() {
    setCollapsed((value) => {
      try {
        window.localStorage.setItem(SIDEBAR_KEY, String(!value));
      } catch {
        // storage unavailable: keep the choice for this session only
      }
      return !value;
    });
  }

  return (
    <div className="flex h-dvh flex-col overflow-hidden bg-background text-foreground">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded-md focus:bg-overlay focus:px-3 focus:py-2 focus:text-sm focus:text-foreground focus:focus-ring"
      >
        Skip to main content
      </a>
      <TopBar
        sections={sections}
        searchActions={searchActions}
        actions={topBarActions}
        onOpenMenu={() => {
          setMobileOpen(true);
        }}
      />
      <div className="flex min-h-0 flex-1">
        <aside
          aria-label="Sidebar"
          className={cn(
            "hidden shrink-0 flex-col border-r border-border-subtle bg-surface-1 md:flex",
            collapsed ? "w-14" : "w-14 lg:w-60",
          )}
        >
          <nav aria-label="Sections" className="min-h-0 flex-1 overflow-y-auto px-2 py-3">
            {/* Tablets always get the icon rail; desktops follow the user's choice. */}
            <SectionNav sections={sections} collapsed className="lg:hidden" />
            <SectionNav sections={sections} collapsed={collapsed} className="max-lg:hidden" />
          </nav>
          <div className="hidden border-t border-border-subtle p-2 lg:block">
            <Tooltip content={collapsed ? "Expand sidebar" : "Collapse sidebar"} side="right">
              <Button
                variant="ghost"
                size="icon-sm"
                aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
                aria-expanded={!collapsed}
                onClick={toggleCollapsed}
                className={cn(!collapsed && "ml-auto flex")}
              >
                {collapsed ? (
                  <PanelLeftOpen aria-hidden="true" />
                ) : (
                  <PanelLeftClose aria-hidden="true" />
                )}
              </Button>
            </Tooltip>
          </div>
        </aside>

        <Drawer open={mobileOpen} onOpenChange={setMobileOpen}>
          <DrawerContent side="left" size="sm" className="max-w-72">
            <DrawerHeader>
              <DrawerTitle>WorldNexus</DrawerTitle>
              <DrawerDescription>Sections</DrawerDescription>
            </DrawerHeader>
            <DrawerBody className="px-2">
              <nav aria-label="Sections">
                <SectionNav
                  sections={sections}
                  onNavigate={() => {
                    setMobileOpen(false);
                  }}
                />
              </nav>
            </DrawerBody>
          </DrawerContent>
        </Drawer>

        <div className="flex min-w-0 flex-1 flex-col">
          <MobileSuggestion />
          <FilterBar className="md:hidden" />
          <main
            id="main"
            ref={mainRef}
            tabIndex={-1}
            className="flex min-h-0 flex-1 flex-col overflow-y-auto focus:outline-none"
          >
            <Suspense fallback={<LoadingState label="Loading page…" className="flex-1" />}>
              <Outlet />
            </Suspense>
          </main>
        </div>
      </div>
    </div>
  );
}

function TopBar({
  sections,
  searchActions,
  actions,
  onOpenMenu,
}: {
  sections: readonly Section[];
  searchActions: ((query: string) => SearchAction[]) | undefined;
  actions: ReactNode;
  onOpenMenu: () => void;
}) {
  const location = useLocation();
  return (
    <header className="flex h-12 shrink-0 items-center gap-2 border-b border-border-subtle bg-surface-1 px-2 md:px-3">
      <Button
        variant="ghost"
        size="icon-sm"
        aria-label="Open navigation"
        className="md:hidden"
        onClick={onOpenMenu}
      >
        <Menu aria-hidden="true" />
      </Button>
      <Link
        to={{ pathname: "/", search: globalSearchString(new URLSearchParams(location.search)) }}
        className="flex items-center gap-2 rounded-md px-1 focus-visible:focus-ring"
      >
        <Wordmark />
      </Link>
      <div className="flex min-w-0 flex-1 justify-end md:justify-center md:px-4">
        <GlobalSearch sections={sections} queryActions={searchActions} />
      </div>
      <FilterBar className="max-md:hidden" inline />
      <div className="flex items-center gap-0.5">
        <NotificationPanel />
        <PreferencesMenu />
        {actions}
      </div>
    </header>
  );
}

/** Country and time range: in the top bar on wide screens, in a row below it on phones. */
function FilterBar({ className, inline = false }: { className?: string; inline?: boolean }) {
  return (
    <div
      role="group"
      aria-label="Global filters"
      className={cn(
        "flex items-center gap-2",
        !inline && "shrink-0 border-b border-border-subtle bg-surface-1 px-3 py-1.5",
        className,
      )}
    >
      <CountrySelector />
      <TimeRangeSelector />
    </div>
  );
}

function Wordmark(): ReactNode {
  return (
    <>
      <svg viewBox="0 0 16 16" aria-hidden="true" className="size-4 text-accent">
        <circle cx="8" cy="8" r="6.5" fill="none" stroke="currentColor" strokeWidth="1.5" />
        <ellipse
          cx="8"
          cy="8"
          rx="2.75"
          ry="6.5"
          fill="none"
          stroke="currentColor"
          strokeWidth="1"
        />
        <path d="M1.5 8h13" stroke="currentColor" strokeWidth="1" />
      </svg>
      <span className="type-label text-foreground">WorldNexus</span>
    </>
  );
}
