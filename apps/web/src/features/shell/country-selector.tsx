import { Check, ChevronDown, Globe } from "lucide-react";
import { useId, useMemo, useRef, useState, type KeyboardEvent } from "react";
import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { ErrorState, LoadingState } from "@/components/ui/states";
import { cn } from "@/lib/utils";
import { useCountries } from "./api";
import { filterCountries } from "./country-filter";
import { useGlobalFilters } from "./use-global-filters";

const WORLD = { code: null, name: "All countries" } as const;

/**
 * Picks the country in focus (the `country` URL parameter). A searchable
 * listbox: type to filter, arrow keys to move, Enter to choose.
 */
export function CountrySelector({ className }: { className?: string }) {
  const { country, setFilter } = useGlobalFilters();
  const countries = useCountries();
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const listRef = useRef<HTMLUListElement>(null);
  const id = useId();

  const options = useMemo(
    () => [
      ...(query.trim() ? [] : [WORLD]),
      ...filterCountries(countries.data ?? [], query).map((c) => ({ code: c.code, name: c.name })),
    ],
    [countries.data, query],
  );
  const selectedName = country
    ? (countries.data?.find((c) => c.code === country)?.name ?? country)
    : WORLD.name;

  function choose(code: string | null) {
    setFilter("country", code);
    setOpen(false);
  }

  function moveTo(index: number) {
    const bounded = Math.max(0, Math.min(options.length - 1, index));
    setActive(bounded);
    listRef.current
      ?.querySelector<HTMLElement>(`[data-index="${String(bounded)}"]`)
      ?.scrollIntoView({ block: "nearest" });
  }

  function onKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === "ArrowDown") moveTo(active + 1);
    else if (event.key === "ArrowUp") moveTo(active - 1);
    else if (event.key === "Home") moveTo(0);
    else if (event.key === "End") moveTo(options.length - 1);
    else if (event.key === "Enter") {
      const option = options[active];
      if (option) choose(option.code);
    } else return;
    event.preventDefault();
  }

  return (
    <Popover
      open={open}
      onOpenChange={(next) => {
        setOpen(next);
        setQuery("");
        setActive(0);
      }}
    >
      <PopoverTrigger asChild>
        <Button
          variant="outline"
          size="sm"
          className={cn("max-w-48 justify-between", className)}
          aria-label={`Country: ${selectedName}`}
        >
          <Globe aria-hidden="true" />
          <span className="truncate">{country ?? "World"}</span>
          <ChevronDown aria-hidden="true" className="text-foreground-subtle" />
        </Button>
      </PopoverTrigger>
      <PopoverContent className="w-72" aria-label="Choose a country">
        <div className="border-b border-border-subtle p-2">
          <input
            type="search"
            role="combobox"
            aria-expanded="true"
            aria-controls={`${id}-list`}
            aria-activedescendant={options[active] ? `${id}-${String(active)}` : undefined}
            aria-autocomplete="list"
            aria-label="Search countries"
            placeholder="Search countries"
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setActive(0);
            }}
            onKeyDown={onKeyDown}
            className="h-8 w-full rounded-md border border-border bg-surface-3 px-2 text-sm text-foreground placeholder:text-foreground-subtle focus-visible:focus-ring"
          />
        </div>
        {countries.isPending ? (
          <LoadingState density="compact" label="Loading countries…" />
        ) : countries.isError ? (
          <ErrorState
            density="compact"
            title="Countries unavailable"
            description="The country list could not be loaded."
            action={
              <Button size="xs" variant="outline" onClick={() => void countries.refetch()}>
                Retry
              </Button>
            }
          />
        ) : (
          <ul
            ref={listRef}
            id={`${id}-list`}
            role="listbox"
            aria-label="Countries"
            className="min-h-0 flex-1 overflow-y-auto p-1"
          >
            {options.length === 0 ? (
              <li role="presentation" className="px-2 py-3 type-small text-foreground-muted">
                No country matches “{query}”.
              </li>
            ) : (
              options.map((option, index) => {
                const selected = option.code === country;
                return (
                  <li
                    key={option.code ?? "world"}
                    id={`${id}-${String(index)}`}
                    data-index={index}
                    role="option"
                    aria-selected={selected}
                    onMouseEnter={() => {
                      setActive(index);
                    }}
                    onClick={() => {
                      choose(option.code);
                    }}
                    className={cn(
                      "flex h-8 cursor-default items-center gap-2 rounded-sm px-2 text-sm",
                      index === active ? "bg-surface-3 text-foreground" : "text-foreground-muted",
                    )}
                  >
                    <span className="w-6 type-data text-foreground-subtle">
                      {option.code ?? "—"}
                    </span>
                    <span className="min-w-0 flex-1 truncate">{option.name}</span>
                    {selected ? <Check aria-hidden="true" className="size-4 text-accent" /> : null}
                  </li>
                );
              })
            )}
          </ul>
        )}
      </PopoverContent>
    </Popover>
  );
}
