import type { ComponentProps } from "react";
import { cn } from "@/lib/utils";

/**
 * A bordered panel section. Flat (no shadow), tight corners and dense
 * padding: cards group related information, they are not decoration.
 */
export function Card({ className, ...props }: ComponentProps<"section">) {
  return (
    <section
      className={cn(
        "flex min-w-0 flex-col rounded-md border border-border-subtle bg-surface-2",
        className,
      )}
      {...props}
    />
  );
}

/** Title row. Put actions (buttons, menus) after CardHeading. */
export function CardHeader({ className, ...props }: ComponentProps<"header">) {
  return (
    <header
      className={cn(
        "flex min-h-10 items-center justify-between gap-2 border-b border-border-subtle px-3 py-2",
        className,
      )}
      {...props}
    />
  );
}

/** Groups the title and description so actions can sit on the right. */
export function CardHeading({ className, ...props }: ComponentProps<"div">) {
  return <div className={cn("flex min-w-0 flex-col gap-0.5", className)} {...props} />;
}

export function CardTitle({ className, ...props }: ComponentProps<"h2">) {
  return <h2 className={cn("type-title truncate text-foreground", className)} {...props} />;
}

export function CardDescription({ className, ...props }: ComponentProps<"p">) {
  return <p className={cn("type-small text-foreground-subtle", className)} {...props} />;
}

export function CardActions({ className, ...props }: ComponentProps<"div">) {
  return <div className={cn("flex shrink-0 items-center gap-1", className)} {...props} />;
}

export function CardContent({ className, ...props }: ComponentProps<"div">) {
  return <div className={cn("min-w-0 flex-1 p-3", className)} {...props} />;
}

export function CardFooter({ className, ...props }: ComponentProps<"footer">) {
  return (
    <footer
      className={cn(
        "flex items-center gap-2 border-t border-border-subtle px-3 py-2 type-small text-foreground-subtle",
        className,
      )}
      {...props}
    />
  );
}
