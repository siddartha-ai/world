import { MonitorCog, Search } from "lucide-react";
import { lazy, Suspense, useCallback, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router";
import { Button } from "@/components/ui/button";
import { Tooltip } from "@/components/ui/tooltip";
import { AppShell, globalSearchString, type SearchAction } from "@/features/shell";
import { desktopBridge } from "@/lib/desktop";
import { SECTIONS } from "./navigation";

// Loaded only inside the desktop app (ADR-0042).
const DesktopIntegration = lazy(() =>
  import("@/features/desktop").then((m) => ({ default: m.DesktopIntegration })),
);

/**
 * The shell, with global search able to search events in Live Intelligence,
 * and in the desktop app a settings link and native notifications.
 */
export function Root() {
  const [bridge] = useState(desktopBridge);
  const navigate = useNavigate();
  const location = useLocation();
  const searchActions = useCallback(
    (query: string): SearchAction[] =>
      query.length >= 2
        ? [
            {
              id: "search-events",
              label: (
                <>
                  Search events for <strong>“{query}”</strong>
                </>
              ),
              hint: "Live Intelligence",
              icon: <Search aria-hidden="true" />,
              run: () => {
                const params = new URLSearchParams(
                  globalSearchString(new URLSearchParams(location.search)),
                );
                params.set("q", query);
                void navigate(`/live?${params.toString()}`);
              },
            },
          ]
        : [],
    [navigate, location.search],
  );
  return (
    <>
      <AppShell
        sections={SECTIONS}
        searchActions={searchActions}
        topBarActions={
          bridge ? (
            <Tooltip content="Desktop settings">
              <Button asChild variant="ghost" size="icon-sm">
                <Link to="/desktop" aria-label="Desktop settings">
                  <MonitorCog aria-hidden="true" />
                </Link>
              </Button>
            </Tooltip>
          ) : undefined
        }
      />
      {bridge ? (
        <Suspense fallback={null}>
          <DesktopIntegration bridge={bridge} />
        </Suspense>
      ) : null}
    </>
  );
}
