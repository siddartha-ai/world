import { cn } from "@/lib/utils";
import { categoryDotClass } from "./category-style";

/** A category name with its color dot. The name carries the meaning. */
export function CategoryBadge({
  slug,
  name,
  className,
}: {
  slug: string;
  name: string;
  className?: string;
}) {
  return (
    <span
      className={cn(
        "inline-flex h-5 max-w-full items-center gap-1.5 rounded-sm border border-border px-1.5 text-xs text-foreground-muted",
        className,
      )}
    >
      <span
        aria-hidden="true"
        className={cn("size-2 shrink-0 rounded-xs", categoryDotClass(slug))}
      />
      <span className="truncate">{name}</span>
    </span>
  );
}
