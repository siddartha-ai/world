import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { categoryDotClass, useCategories } from "@/features/events";
import { cn } from "@/lib/utils";

interface CategoryFilterProps {
  selected: readonly string[];
  onToggle: (slug: string) => void;
  onClear: () => void;
  /** Event counts per category in the current view, when known. */
  counts?: ReadonlyMap<string, number>;
}

/** Toggle buttons for the top-level categories. None selected means all. */
export function CategoryFilter({ selected, onToggle, onClear, counts }: CategoryFilterProps) {
  const categories = useCategories();
  if (categories.isPending) {
    return (
      <div className="flex gap-1.5" aria-hidden="true">
        {[0, 1, 2, 3, 4].map((i) => (
          <Skeleton key={i} className="h-7 w-24" />
        ))}
      </div>
    );
  }
  if (categories.isError) {
    return <p className="type-small text-foreground-muted">Categories unavailable</p>;
  }
  return (
    <div
      role="group"
      aria-label="Categories"
      className="flex flex-nowrap items-center gap-1.5 md:flex-wrap"
    >
      <Button
        size="sm"
        variant={selected.length === 0 ? "secondary" : "ghost"}
        aria-pressed={selected.length === 0}
        onClick={onClear}
      >
        All
      </Button>
      {categories.data.map((category) => {
        const pressed = selected.includes(category.slug);
        const count = counts?.get(category.slug);
        return (
          <Button
            key={category.slug}
            size="sm"
            variant={pressed ? "secondary" : "ghost"}
            aria-pressed={pressed}
            onClick={() => {
              onToggle(category.slug);
            }}
            className={cn("shrink-0", pressed && "border-border-strong")}
          >
            <span
              aria-hidden="true"
              className={cn("size-2 rounded-xs", categoryDotClass(category.slug))}
            />
            {category.name}
            {count !== undefined ? (
              <span className="type-data text-foreground-subtle">{count}</span>
            ) : null}
          </Button>
        );
      })}
    </div>
  );
}
