import type { ReactNode } from "react";
import { Link } from "react-router";
import { SeverityBadge } from "@/components/severity";
import { categoryDotClass, eventHeadline, type EventSummary } from "@/features/events";
import { formatRelative } from "@/lib/format";
import { cn } from "@/lib/utils";

/*
 * Small building blocks of the mobile pages. Touch targets are at least
 * 44px tall (WCAG 2.5.5 / platform guidelines); text never relies on color.
 */

export function MobilePage({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <div className={cn("mx-auto flex w-full max-w-xl flex-col gap-3 p-3", className)}>
      {children}
    </div>
  );
}

export function MobileHeading({ title, description }: { title: string; description?: ReactNode }) {
  return (
    <div className="flex flex-col gap-0.5 px-1">
      <h1 className="type-title text-foreground">{title}</h1>
      {description ? <p className="type-small text-foreground-muted">{description}</p> : null}
    </div>
  );
}

/** A horizontally scrolling row of toggle chips. */
export function ChipRow({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div
      role="group"
      aria-label={label}
      className="-mx-3 flex gap-2 overflow-x-auto px-3 pb-1 [scrollbar-width:none]"
    >
      {children}
    </div>
  );
}

export function Chip({
  pressed,
  onClick,
  children,
}: {
  pressed: boolean;
  onClick: () => void;
  children: ReactNode;
}) {
  return (
    <button
      type="button"
      aria-pressed={pressed}
      onClick={onClick}
      className={cn(
        "inline-flex min-h-11 shrink-0 items-center gap-1.5 rounded-full border px-3.5 text-sm font-medium whitespace-nowrap focus-visible:focus-ring",
        pressed
          ? "border-transparent bg-accent-solid text-accent-solid-foreground"
          : "border-border bg-surface-2 text-foreground hover:border-border-strong",
      )}
    >
      {children}
    </button>
  );
}

/** One event in a mobile list: the whole card is a single link to its details. */
export function EventCard({
  event,
  now,
  more,
}: {
  event: EventSummary;
  now?: Date;
  /** How many more events share its article ("+3 more events from this article"). */
  more?: string | null;
}) {
  const place = event.location?.place_name ?? event.country?.name ?? null;
  return (
    <li className="[content-visibility:auto] [contain-intrinsic-size:auto_7rem]">
      <Link
        to={`/m/events/${event.id}`}
        className="flex flex-col gap-1.5 rounded-lg border border-border-subtle bg-surface-1 p-3 hover:border-border focus-visible:focus-ring active:bg-surface-2"
      >
        <span className="flex items-center gap-2 text-xs text-foreground-muted">
          <span
            aria-hidden="true"
            className={cn("size-2 shrink-0 rounded-full", categoryDotClass(event.category.slug))}
          />
          <span className="truncate">{event.category.name}</span>
          <span aria-hidden="true">·</span>
          <time dateTime={event.occurred_at} className="shrink-0">
            {formatRelative(event.occurred_at, now)}
          </time>
          <SeverityBadge level={event.severity.level} className="ml-auto" />
        </span>
        <span className="line-clamp-3 text-base leading-snug font-medium break-words text-foreground">
          {eventHeadline(event)}
        </span>
        {place ? <span className="truncate text-sm text-foreground-muted">{place}</span> : null}
        {more ? <span className="text-xs text-foreground-muted">{more}</span> : null}
      </Link>
    </li>
  );
}
