import type { ComponentProps, ReactNode } from "react";
import { cn } from "@/lib/utils";

/*
 * Layout building blocks for pages inside the shell's main area.
 * A page is a PageContainer holding a PageHeader and its content.
 */

interface PageContainerProps extends ComponentProps<"div"> {
  /** "full" removes padding and max width (the globe, split views). */
  width?: "default" | "wide" | "full";
}

export function PageContainer({ width = "default", className, ...props }: PageContainerProps) {
  return (
    <div
      className={cn(
        "flex min-h-0 w-full flex-1 flex-col",
        width === "default" && "mx-auto max-w-6xl gap-4 p-4 md:p-6",
        width === "wide" && "gap-4 p-3 md:p-4",
        className,
      )}
      {...props}
    />
  );
}

interface PageHeaderProps {
  title: string;
  description?: ReactNode;
  /** Buttons or status shown at the right of the title. */
  actions?: ReactNode;
  icon?: ReactNode;
  className?: string;
}

/** The page's single h1. */
export function PageHeader({ title, description, actions, icon, className }: PageHeaderProps) {
  return (
    <header className={cn("flex flex-wrap items-start justify-between gap-3", className)}>
      <div className="flex min-w-0 items-start gap-3">
        {icon ? <div className="mt-0.5 text-foreground-subtle [&_svg]:size-5">{icon}</div> : null}
        <div className="flex min-w-0 flex-col gap-1">
          <h1 className="type-display text-foreground">{title}</h1>
          {description ? (
            <div className="max-w-prose type-small text-foreground-muted">{description}</div>
          ) : null}
        </div>
      </div>
      {actions ? <div className="flex shrink-0 items-center gap-2">{actions}</div> : null}
    </header>
  );
}
