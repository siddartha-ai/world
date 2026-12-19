import { ArrowRight, Search } from "lucide-react";
import { useEffect, useId, useMemo, useState, type KeyboardEvent, type ReactNode } from "react";
import { useLocation, useNavigate } from "react-router";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { Kbd } from "@/components/ui/kbd";
import { cn } from "@/lib/utils";
import { globalSearchString } from "./global-filters";
import type { Section } from "./section";

export interface SearchAction {
  id: string;
  label: ReactNode;
  hint?: string;
  icon?: ReactNode;
  run: () => void;
}

interface GlobalSearchProps {
  sections: readonly Section[];
  /**
   * Extra actions for a non-empty query, e.g. "Search events for …". Only
   * features that exist contribute actions; nothing is suggested otherwise.
   */
  queryActions?: (query: string) => SearchAction[];
}

function isTypingTarget(target: EventTarget | null): boolean {
  return (
    target instanceof HTMLElement &&
    (target.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName))
  );
}

/**
 * The global search: a command dialog opened with Ctrl+K / ⌘K or "/".
 * Jumps to sections and runs the query actions features provide.
 */
export function GlobalSearch({ sections, queryActions }: GlobalSearchProps) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const navigate = useNavigate();
  const location = useLocation();
  const id = useId();

  useEffect(() => {
    function onKeyDown(event: globalThis.KeyboardEvent) {
      const command = event.key.toLowerCase() === "k" && (event.metaKey || event.ctrlKey);
      const slash = event.key === "/" && !isTypingTarget(event.target);
      if (command || slash) {
        event.preventDefault();
        setOpen(true);
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
    };
  }, []);

  const actions = useMemo<SearchAction[]>(() => {
    const q = query.trim().toLowerCase();
    const search = globalSearchString(new URLSearchParams(location.search));
    const fromQuery = q && queryActions ? queryActions(query.trim()) : [];
    const matching = sections
      .filter((s) => !q || s.label.toLowerCase().includes(q) || s.summary.toLowerCase().includes(q))
      .map<SearchAction>((s) => {
        const Icon = s.icon;
        return {
          id: `section-${s.id}`,
          label: s.label,
          hint: s.status === "coming-soon" ? "Not built yet" : "Go to section",
          icon: <Icon aria-hidden="true" />,
          run: () => {
            void navigate({ pathname: s.path, search });
          },
        };
      });
    // Sections first: typing a section name should still jump there on Enter.
    return [...matching, ...fromQuery];
  }, [query, sections, queryActions, navigate, location.search]);

  function close() {
    setOpen(false);
    setQuery("");
    setActive(0);
  }

  function run(action: SearchAction | undefined) {
    if (!action) return;
    close();
    action.run();
  }

  function onKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === "ArrowDown") setActive((i) => Math.min(actions.length - 1, i + 1));
    else if (event.key === "ArrowUp") setActive((i) => Math.max(0, i - 1));
    else if (event.key === "Enter") run(actions[active]);
    else return;
    event.preventDefault();
  }

  const isMac = typeof navigator !== "undefined" && /Mac|iPhone|iPad/.test(navigator.platform);

  return (
    <>
      <Button
        variant="outline"
        size="sm"
        onClick={() => {
          setOpen(true);
        }}
        aria-keyshortcuts="Control+K Meta+K /"
        className="w-full max-w-80 justify-start text-foreground-muted max-md:hidden"
      >
        <Search aria-hidden="true" />
        <span className="flex-1 text-left">Search…</span>
        <Kbd>{isMac ? "⌘K" : "Ctrl K"}</Kbd>
      </Button>
      <Button
        variant="ghost"
        size="icon-sm"
        aria-label="Search"
        className="md:hidden"
        onClick={() => {
          setOpen(true);
        }}
      >
        <Search aria-hidden="true" />
      </Button>
      <Dialog
        open={open}
        onOpenChange={(next) => {
          if (next) setOpen(true);
          else close();
        }}
      >
        <DialogContent size="md" showClose={false} className="top-[12dvh] translate-y-0 p-0">
          <DialogTitle className="sr-only">Search</DialogTitle>
          <DialogDescription className="sr-only">
            Type to search. Use the arrow keys to choose a result and Enter to open it.
          </DialogDescription>
          <div className="flex items-center gap-2 border-b border-border-subtle px-3">
            <Search aria-hidden="true" className="size-4 text-foreground-subtle" />
            <input
              autoFocus
              role="combobox"
              aria-expanded="true"
              aria-controls={`${id}-results`}
              aria-activedescendant={actions[active] ? `${id}-${String(active)}` : undefined}
              aria-autocomplete="list"
              aria-label="Search WorldNexus"
              placeholder="Search sections and events…"
              value={query}
              onChange={(e) => {
                setQuery(e.target.value);
                setActive(0);
              }}
              onKeyDown={onKeyDown}
              className="h-11 min-w-0 flex-1 bg-transparent text-base text-foreground placeholder:text-foreground-subtle focus:outline-none"
            />
            <Kbd>Esc</Kbd>
          </div>
          <ul
            id={`${id}-results`}
            role="listbox"
            aria-label="Results"
            className="max-h-[50dvh] overflow-y-auto p-1"
          >
            {actions.length === 0 ? (
              <li
                role="presentation"
                className="px-3 py-6 text-center type-small text-foreground-muted"
              >
                No section matches “{query}”.
              </li>
            ) : (
              actions.map((action, index) => (
                <li
                  key={action.id}
                  id={`${id}-${String(index)}`}
                  role="option"
                  aria-selected={index === active}
                  onMouseEnter={() => {
                    setActive(index);
                  }}
                  onClick={() => {
                    run(action);
                  }}
                  className={cn(
                    "flex h-9 cursor-default items-center gap-2.5 rounded-sm px-2 text-sm [&_svg]:size-4 [&_svg]:shrink-0",
                    index === active
                      ? "bg-surface-3 text-foreground [&_svg]:text-foreground"
                      : "text-foreground-muted [&_svg]:text-foreground-subtle",
                  )}
                >
                  {action.icon}
                  <span className="min-w-0 flex-1 truncate">{action.label}</span>
                  {action.hint ? (
                    <span className="type-small text-foreground-subtle">{action.hint}</span>
                  ) : null}
                  {index === active ? <ArrowRight aria-hidden="true" /> : null}
                </li>
              ))
            )}
          </ul>
        </DialogContent>
      </Dialog>
    </>
  );
}
