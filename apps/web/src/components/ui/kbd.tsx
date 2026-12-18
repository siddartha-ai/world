import type { ComponentProps } from "react";
import { cn } from "@/lib/utils";

/** A keyboard key, for shortcut hints: <Kbd>Esc</Kbd>. */
export function Kbd({ className, ...props }: ComponentProps<"kbd">) {
  return (
    <kbd
      className={cn(
        "inline-flex h-5 min-w-5 items-center justify-center rounded-xs border border-border bg-surface-3 px-1 font-mono text-2xs text-foreground-muted",
        className,
      )}
      {...props}
    />
  );
}
