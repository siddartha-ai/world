import { Info } from "lucide-react";
import { useState } from "react";
import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardHeading,
  CardTitle,
} from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { formatInteger } from "@/lib/format";
import { cn } from "@/lib/utils";
import { useCountryRisk, type CategoryRisk, type RiskWindowDays } from "./api";
import { ACTIVITY_LABELS, ACTIVITY_TONES, categoryLabel, explainActivity, percent } from "./labels";

const WINDOWS: readonly RiskWindowDays[] = [7, 30];

/**
 * Risk indicators for a country (ADR-0041): per category, activity against the
 * usual range, severity mix and concentration, each with its inputs. Descriptive,
 * not a forecast; no combined score.
 */
export function CountryRiskCard({ code, className }: { code: string; className?: string }) {
  const [days, setDays] = useState<RiskWindowDays>(30);
  const risk = useCountryRisk(code, days);
  return (
    <Card className={className} aria-labelledby="risk-indicators-title">
      <CardHeader>
        <CardHeading>
          <CardTitle id="risk-indicators-title">Risk indicators</CardTitle>
          <CardDescription>
            What stored events show against this country&apos;s usual levels. Not a forecast and not
            a probability.
          </CardDescription>
        </CardHeading>
        <div role="group" aria-label="Indicator period" className="flex shrink-0 gap-1">
          {WINDOWS.map((w) => (
            <button
              key={w}
              type="button"
              aria-pressed={days === w}
              onClick={() => {
                setDays(w);
              }}
              className={cn(
                "h-7 rounded-md border px-2 text-xs font-medium whitespace-nowrap focus-visible:focus-ring",
                days === w
                  ? "border-transparent bg-accent-solid text-accent-solid-foreground"
                  : "border-border bg-surface-2 text-foreground hover:border-border-strong",
              )}
            >
              {w} days
            </button>
          ))}
        </div>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        {risk.isPending ? (
          <Skeleton className="h-32 w-full" />
        ) : risk.isError ? (
          <ErrorState density="compact" title="Risk indicators could not be loaded" />
        ) : risk.data.categories.length === 0 ? (
          <EmptyState
            density="compact"
            kind="empty"
            title="No events to compute indicators from"
            description="No stored events are placed in this country in the period or the eight before it."
          />
        ) : (
          <ul
            className="flex flex-col divide-y divide-border-subtle"
            aria-label="Indicators by category"
          >
            {risk.data.categories.map((c) => (
              <CategoryRow key={c.category} item={c} days={days} />
            ))}
          </ul>
        )}
        {risk.data ? (
          <>
            <p className="flex items-start gap-1.5 type-small text-foreground-muted">
              <Info aria-hidden="true" className="mt-0.5 size-3.5 shrink-0" />
              <span>Dependencies: {risk.data.dependencies.reason}</span>
            </p>
            <details className="type-small text-foreground-muted">
              <summary className="cursor-pointer rounded-sm focus-visible:focus-ring">
                Method and limitations ({risk.data.method_version})
              </summary>
              <ul className="mt-1.5 list-disc space-y-1 pl-5">
                {risk.data.limitations.map((line) => (
                  <li key={line}>{line}</li>
                ))}
              </ul>
            </details>
          </>
        ) : null}
      </CardContent>
    </Card>
  );
}

function CategoryRow({ item, days }: { item: CategoryRisk; days: number }) {
  const { activity, severity, concentration } = item;
  return (
    <li className="flex flex-col gap-1.5 py-2.5 first:pt-0 last:pb-0">
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-medium text-foreground">{categoryLabel(item.category)}</span>
        <Badge tone={ACTIVITY_TONES[activity.state]}>{ACTIVITY_LABELS[activity.state]}</Badge>
        {activity.ratio !== null ? (
          <span className="text-xs text-foreground-muted tabular-nums">
            {activity.ratio.toFixed(1)}× expected
          </span>
        ) : null}
      </div>
      <p className="text-sm text-foreground-muted">{explainActivity(activity, days)}</p>
      <dl className="grid grid-cols-1 gap-x-4 gap-y-0.5 text-xs sm:grid-cols-2">
        <div className="flex gap-1.5">
          <dt className="text-foreground-muted">Severe or extreme:</dt>
          <dd className="text-foreground">
            {severity.state === "stated"
              ? `${percent(severity.share)} of ${formatInteger(severity.rated)} rated (90% interval ${percent(severity.lower)}–${percent(severity.upper)})`
              : `too few rated events (${formatInteger(severity.rated)} rated, ${formatInteger(severity.unrated)} without a severity)`}
          </dd>
        </div>
        <div className="flex gap-1.5">
          <dt className="text-foreground-muted">Share of world events:</dt>
          <dd className="text-foreground">
            {percent(concentration.share, 1)} ({formatInteger(concentration.country_events)} of{" "}
            {formatInteger(concentration.world_events)})
          </dd>
        </div>
        <div className="flex gap-1.5 sm:col-span-2">
          <dt className="text-foreground-muted">Sources:</dt>
          <dd className="text-foreground">{item.sources.join(", ") || "unknown"}</dd>
        </div>
      </dl>
    </li>
  );
}
