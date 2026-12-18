import type { ComponentProps } from "react";
import { cn } from "@/lib/utils";

/**
 * A placeholder block shaped like the content that is loading. Decorative:
 * the surrounding region announces loading (see LoadingState / DataTable).
 * Never fill a skeleton with sample text or numbers.
 */
export function Skeleton({ className, ...props }: ComponentProps<"div">) {
  return (
    <div
      aria-hidden="true"
      className={cn("animate-pulse-subtle rounded-sm bg-border", className)}
      {...props}
    />
  );
}

/** A few lines of text-shaped skeleton; the last line is shorter. */
export function SkeletonText({ lines = 3, className }: { lines?: number; className?: string }) {
  return (
    <div aria-hidden="true" className={cn("flex flex-col gap-2", className)}>
      {Array.from({ length: lines }, (_, index) => (
        <Skeleton key={index} className={cn("h-3", index === lines - 1 ? "w-3/5" : "w-full")} />
      ))}
    </div>
  );
}
