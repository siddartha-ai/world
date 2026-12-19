import { Search } from "lucide-react";
import { useCallback } from "react";
import { useLocation, useNavigate } from "react-router";
import { AppShell, globalSearchString, type SearchAction } from "@/features/shell";
import { SECTIONS } from "./navigation";

/** The shell, with global search able to search events in Live Intelligence. */
export function Root() {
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
  return <AppShell sections={SECTIONS} searchActions={searchActions} />;
}
