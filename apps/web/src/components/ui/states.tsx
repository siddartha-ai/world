import { CircleSlash, Inbox, SearchX, TriangleAlert, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";
import { cn } from "@/lib/utils";
import { Spinner } from "./spinner";

/*
 * Loading, empty and error states. Every data region renders exactly one of:
 * its data, LoadingState (or skeletons), EmptyState or ErrorState. A region
 * never shows placeholder or sample data to look operational
 * (ADR-0010, docs/frontend/design-system.md).
 */

type Density = "compact" | "default";

const frame: Record<Density, string> = {
  compact: "gap-1.5 px-3 py-4",
  default: "gap-2 px-4 py-10",
};

interface LoadingStateProps {
  /** What is loading, read by screen readers and shown beside the spinner. */
  label?: string;
  density?: Density;
  className?: string;
}

/** A polite live region with a spinner and a short label. */
export function LoadingState({
  label = "Loading…",
  density = "default",
  className,
}: LoadingStateProps) {
  return (
    <div
      role="status"
      aria-live="polite"
      className={cn(
        "flex items-center justify-center text-foreground-muted type-small",
        frame[density],
        className,
      )}
    >
      <Spinner size={density === "compact" ? 14 : 16} />
      <span>{label}</span>
    </div>
  );
}

/**
 * Why a region is empty:
 * - `empty`: the request succeeded and there is nothing to show yet.
 * - `no-results`: filters or a search exclude everything.
 * - `unavailable`: the data source is not connected, disabled or not built yet.
 */
export type EmptyKind = "empty" | "no-results" | "unavailable";

const emptyIcons: Record<EmptyKind, LucideIcon> = {
  empty: Inbox,
  "no-results": SearchX,
  unavailable: CircleSlash,
};

interface EmptyStateProps {
  kind?: EmptyKind;
  title: string;
  description?: ReactNode;
  /** Usually one Button: "Clear filters", "Configure source". */
  action?: ReactNode;
  density?: Density;
  className?: string;
}

export function EmptyState({
  kind = "empty",
  title,
  description,
  action,
  density = "default",
  className,
}: EmptyStateProps) {
  const Icon = emptyIcons[kind];
  return (
    <div
      className={cn(
        "flex flex-col items-center justify-center text-center",
        frame[density],
        className,
      )}
    >
      <Icon aria-hidden="true" className="size-5 text-foreground-subtle" strokeWidth={1.5} />
      <p className="type-title text-foreground">{title}</p>
      {description ? (
        <div className="max-w-prose type-small text-foreground-muted">{description}</div>
      ) : null}
      {action ? <div className="mt-2 flex items-center gap-2">{action}</div> : null}
    </div>
  );
}

interface ErrorStateProps {
  title?: string;
  description?: ReactNode;
  /**
   * A reference the user can quote when reporting the problem, such as the
   * API's request ID. Never pass stack traces, tokens or raw responses.
   */
  reference?: string;
  /** Usually a "Retry" Button. */
  action?: ReactNode;
  density?: Density;
  className?: string;
}

/** An alert region: announced immediately by screen readers. */
export function ErrorState({
  title = "Something went wrong",
  description,
  reference,
  action,
  density = "default",
  className,
}: ErrorStateProps) {
  return (
    <div
      role="alert"
      className={cn(
        "flex flex-col items-center justify-center text-center",
        frame[density],
        className,
      )}
    >
      <TriangleAlert aria-hidden="true" className="size-5 text-danger" strokeWidth={1.5} />
      <p className="type-title text-foreground">{title}</p>
      {description ? (
        <div className="max-w-prose type-small text-foreground-muted">{description}</div>
      ) : null}
      {reference ? (
        <p className="type-small text-foreground-subtle">
          Reference <code className="type-data text-foreground-muted">{reference}</code>
        </p>
      ) : null}
      {action ? <div className="mt-2 flex items-center gap-2">{action}</div> : null}
    </div>
  );
}
