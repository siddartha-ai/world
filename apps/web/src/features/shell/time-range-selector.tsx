import { Clock } from "lucide-react";
import { useId } from "react";
import { cn } from "@/lib/utils";
import { isTimeRangeId, TIME_RANGES } from "./global-filters";
import { useGlobalFilters } from "./use-global-filters";

/** Picks the time range every view uses (the `range` URL parameter). */
export function TimeRangeSelector({ className }: { className?: string }) {
  const { range, setFilter } = useGlobalFilters();
  const id = useId();
  return (
    <div className={cn("relative flex items-center", className)}>
      <label htmlFor={id} className="sr-only">
        Time range
      </label>
      <Clock
        aria-hidden="true"
        className="pointer-events-none absolute left-2 size-3.5 text-foreground-muted"
      />
      <select
        id={id}
        value={range}
        onChange={(e) => {
          if (isTimeRangeId(e.target.value)) setFilter("range", e.target.value);
        }}
        className="h-7 cursor-pointer appearance-none rounded-md border border-border bg-transparent pr-2.5 pl-7 text-sm text-foreground hover:border-border-strong hover:bg-surface-3 focus-visible:focus-ring"
      >
        {TIME_RANGES.map((r) => (
          <option key={r.id} value={r.id}>
            {r.label}
          </option>
        ))}
      </select>
    </div>
  );
}
