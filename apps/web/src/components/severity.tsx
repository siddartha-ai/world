import { cn } from "@/lib/utils";
import { SEVERITY_LABELS, SEVERITY_RANK, type SeverityLevel } from "@/lib/severity";

/*
 * Severity is never shown by color alone: every form pairs the hue with a
 * four-step meter (filled steps = rank) and, except in the bare meter, the
 * level's name.
 */

const text: Record<SeverityLevel, string> = {
  unknown: "text-severity-unknown",
  minor: "text-severity-minor",
  moderate: "text-severity-moderate",
  severe: "text-severity-severe",
  extreme: "text-severity-extreme",
};

const fill: Record<SeverityLevel, string> = {
  unknown: "bg-severity-unknown-subtle",
  minor: "bg-severity-minor-subtle",
  moderate: "bg-severity-moderate-subtle",
  severe: "bg-severity-severe-subtle",
  extreme: "bg-severity-extreme-subtle",
};

interface SeverityMeterProps {
  level: SeverityLevel;
  className?: string;
}

/**
 * Four ascending bars; `rank` of them filled with the level color. Unknown
 * shows four dashed outlines. Decorative: always pair it with a label (as
 * SeverityBadge does) or give its container an accessible name.
 */
export function SeverityMeter({ level, className }: SeverityMeterProps) {
  const rank = SEVERITY_RANK[level];
  return (
    <span
      aria-hidden="true"
      className={cn("inline-flex h-3 items-end gap-px", text[level], className)}
    >
      {[1, 2, 3, 4].map((step) => (
        <span
          key={step}
          style={{ height: `${String(25 * step)}%` }}
          className={cn(
            "w-[3px] rounded-[1px]",
            level === "unknown"
              ? "border border-dashed border-current opacity-70"
              : step <= rank
                ? "bg-current"
                : "bg-current opacity-20",
          )}
        />
      ))}
    </span>
  );
}

interface SeverityBadgeProps {
  level: SeverityLevel;
  /** Show only the meter, with the label kept for screen readers (dense tables). */
  compact?: boolean;
  className?: string;
}

/** Severity level as a badge: meter + name on a tinted fill. */
export function SeverityBadge({ level, compact = false, className }: SeverityBadgeProps) {
  const label = SEVERITY_LABELS[level];
  return (
    <span
      className={cn(
        "inline-flex h-5 shrink-0 items-center gap-1.5 rounded-sm px-1.5 text-xs font-medium whitespace-nowrap",
        compact ? "bg-transparent px-0" : fill[level],
        text[level],
        className,
      )}
      title={compact ? `Severity: ${label}` : undefined}
    >
      <SeverityMeter level={level} />
      <span className={cn(compact && "sr-only")}>
        <span className="sr-only">Severity: </span>
        {label}
      </span>
    </span>
  );
}
