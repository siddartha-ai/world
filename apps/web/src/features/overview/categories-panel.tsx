import { Skeleton } from "@/components/ui/skeleton";
import { categoryDotClass, useCategories } from "@/features/events";
import { formatInteger } from "@/lib/format";
import { cn } from "@/lib/utils";

interface CategoriesPanelProps {
  selected: readonly string[];
  onToggle: (slug: string) => void;
  onClear: () => void;
  /** Events per category in the current window, when known. */
  counts: ReadonlyMap<string, number> | undefined;
}

/** The intelligence categories as a filter list with event counts. */
export function CategoriesPanel({ selected, onToggle, onClear, counts }: CategoriesPanelProps) {
  const categories = useCategories();
  return (
    <section aria-labelledby="categories-heading" className="flex flex-col gap-1">
      <div className="flex items-center justify-between px-1">
        <h2 id="categories-heading" className="type-label text-foreground-muted">
          Intelligence categories
        </h2>
        {selected.length > 0 ? (
          <button
            type="button"
            onClick={onClear}
            className="type-small text-accent hover:underline focus-visible:focus-ring"
          >
            Show all
          </button>
        ) : null}
      </div>
      {categories.isPending ? (
        <div className="flex flex-col gap-1.5" aria-label="Loading categories">
          {[0, 1, 2, 3, 4].map((i) => (
            <Skeleton key={i} className="h-7 w-full" />
          ))}
        </div>
      ) : categories.isError ? (
        <p className="px-1 type-small text-foreground-muted">Categories unavailable</p>
      ) : (
        <ul className="flex flex-col">
          {categories.data.map((category) => {
            const pressed = selected.includes(category.slug);
            const count = counts?.get(category.slug) ?? (counts ? 0 : undefined);
            return (
              <li key={category.slug}>
                <button
                  type="button"
                  aria-pressed={pressed}
                  onClick={() => {
                    onToggle(category.slug);
                  }}
                  className={cn(
                    "flex w-full items-center gap-2 rounded-sm px-2 py-1.5 text-left type-body hover:bg-surface-3 focus-visible:focus-ring",
                    pressed ? "bg-surface-3 text-foreground" : "text-foreground-muted",
                  )}
                >
                  <span
                    aria-hidden="true"
                    className={cn("size-2 shrink-0 rounded-xs", categoryDotClass(category.slug))}
                  />
                  <span className="min-w-0 flex-1 truncate">{category.name}</span>
                  {count !== undefined ? (
                    <span className="type-data text-foreground-subtle">{formatInteger(count)}</span>
                  ) : null}
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
