import { Bookmark, Trash2 } from "lucide-react";
import { useState, type SyntheticEvent } from "react";
import { Link, useSearchParams } from "react-router";
import { Button } from "@/components/ui/button";
import { useWatchlists } from "./use-watchlists";
import { MAX_NAME_LENGTH, watchlistSearch } from "./watchlists";

/** Saved views of the overview, stored in this browser only. */
export function WatchlistsPanel() {
  const [params] = useSearchParams();
  const { lists, save, remove } = useWatchlists();
  const [name, setName] = useState("");
  const current = watchlistSearch(params);

  function onSubmit(event: SyntheticEvent) {
    event.preventDefault();
    save(name, current);
    setName("");
  }

  return (
    <section aria-labelledby="watchlists-heading" className="flex flex-col gap-1.5">
      <div className="flex items-baseline justify-between px-1">
        <h2 id="watchlists-heading" className="type-label text-foreground-muted">
          Saved watchlists
        </h2>
        <span className="type-small text-foreground-subtle">On this device</span>
      </div>
      {lists.length === 0 ? (
        <p className="px-1 type-small text-foreground-muted">
          Save the current filters to come back to them in one click.
        </p>
      ) : (
        <ul className="flex flex-col">
          {lists.map((list) => (
            <li key={list.id} className="group flex items-center gap-1">
              <Link
                to={list.search ? `/?${list.search}` : "/"}
                aria-current={list.search === current ? "page" : undefined}
                className="flex min-w-0 flex-1 items-center gap-2 rounded-sm px-2 py-1.5 type-body text-foreground-muted hover:bg-surface-3 hover:text-foreground focus-visible:focus-ring aria-[current=page]:bg-surface-3 aria-[current=page]:text-foreground"
              >
                <Bookmark aria-hidden="true" className="size-3.5 shrink-0" />
                <span className="truncate">{list.name}</span>
              </Link>
              <Button
                size="icon-xs"
                variant="ghost"
                aria-label={`Delete watchlist ${list.name}`}
                onClick={() => {
                  remove(list.id);
                }}
              >
                <Trash2 aria-hidden="true" />
              </Button>
            </li>
          ))}
        </ul>
      )}
      <form onSubmit={onSubmit} className="flex items-center gap-1 px-1">
        <label htmlFor="watchlist-name" className="sr-only">
          Watchlist name
        </label>
        <input
          id="watchlist-name"
          value={name}
          maxLength={MAX_NAME_LENGTH}
          placeholder="Name these filters"
          onChange={(event) => {
            setName(event.target.value);
          }}
          className="h-7 min-w-0 flex-1 rounded-sm border border-border bg-surface-1 px-2 type-small text-foreground placeholder:text-foreground-subtle focus-visible:focus-ring"
        />
        <Button type="submit" size="xs" variant="outline" disabled={!name.trim()}>
          Save
        </Button>
      </form>
    </section>
  );
}
