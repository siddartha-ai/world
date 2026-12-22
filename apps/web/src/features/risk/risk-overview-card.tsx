import { Link } from "react-router";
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
import { useRiskOverview } from "./api";
import { categoryLabel } from "./labels";

const SHOWN = 10;

/** Country and category pairs whose last 30 days are above their usual range. */
export function RiskOverviewCard({ linkTo }: { linkTo: (code: string) => string }) {
  const overview = useRiskOverview(30);
  const states = overview.data?.states ?? {};
  const compared =
    (states.above_usual ?? 0) + (states.within_usual ?? 0) + (states.below_usual ?? 0);
  return (
    <Card aria-labelledby="unusual-activity-title">
      <CardHeader>
        <CardHeading>
          <CardTitle id="unusual-activity-title">Unusual activity</CardTitle>
          <CardDescription>
            Countries whose events in the last 30 days are above their usual range for a category.
            Descriptive, not a forecast.
          </CardDescription>
        </CardHeading>
      </CardHeader>
      <CardContent className="flex flex-col gap-2">
        {overview.isPending ? (
          <Skeleton className="h-24 w-full" />
        ) : overview.isError ? (
          <ErrorState density="compact" title="Risk indicators could not be loaded" />
        ) : overview.data.above_usual.length === 0 ? (
          <EmptyState
            density="compact"
            kind="empty"
            title="Nothing above its usual range"
            description={
              compared === 0
                ? "No country and category has enough covered history to compare yet."
                : `${formatInteger(compared)} country and category pairs compared.`
            }
          />
        ) : (
          <>
            <ul className="flex flex-col gap-1" aria-label="Above usual range">
              {overview.data.above_usual.slice(0, SHOWN).map((item) => (
                <li key={`${item.country.code}-${item.category}`}>
                  <Link
                    to={linkTo(item.country.code)}
                    className="flex items-center gap-2 rounded-sm px-1 py-1 text-sm hover:bg-surface-2 focus-visible:focus-ring"
                  >
                    <span className="min-w-0 flex-1 truncate text-foreground">
                      {item.country.name}
                      <span className="text-foreground-muted">
                        {" "}
                        · {categoryLabel(item.category)}
                      </span>
                    </span>
                    <span className="text-xs text-foreground-muted tabular-nums">
                      {formatInteger(item.activity.observed)} vs{" "}
                      {item.activity.usual?.expected.toFixed(1) ?? "–"} expected
                    </span>
                    <Badge tone="warning" size="sm">
                      {item.activity.ratio?.toFixed(1) ?? "–"}×
                    </Badge>
                  </Link>
                </li>
              ))}
            </ul>
            <p className="type-small text-foreground-muted">
              {formatInteger(states.above_usual ?? 0)} of {formatInteger(compared)} compared pairs
              are above their usual range. Counts follow source coverage: GDELT counts news reports,
              not incidents.
            </p>
          </>
        )}
      </CardContent>
    </Card>
  );
}
