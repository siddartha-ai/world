import { FlaskConical } from "lucide-react";
import { Link } from "react-router";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardHeading,
  CardTitle,
} from "@/components/ui/card";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { Skeleton } from "@/components/ui/skeleton";
import { PageContainer, PageHeader } from "@/features/shell";
import { formatDateTime } from "@/lib/format";
import { useSavedScenarios, useScenarioModels } from "./api";
import { formatMetric } from "./format";

/** The Scenario Lab: pick a model to start from, or open a saved scenario. */
export function ScenarioLabPage() {
  const models = useScenarioModels();
  const saved = useSavedScenarios();
  const items = saved.data?.pages.flatMap((p) => p.items) ?? [];

  return (
    <PageContainer>
      <PageHeader
        title="Scenario Lab"
        icon={<FlaskConical aria-hidden="true" />}
        description="Explore hypothetical what-if scenarios with transparent, deterministic models. Results are model output from the assumptions you set, never forecasts."
      />
      <section aria-labelledby="models-heading" className="flex flex-col gap-3">
        <h2 id="models-heading" className="type-title text-foreground">
          Start a scenario
        </h2>
        {models.isPending ? (
          <Skeleton className="h-40 w-full" />
        ) : models.isError ? (
          <ErrorState
            title="Could not load the scenario models"
            description="The API may be unavailable."
            action={
              <Button
                size="sm"
                onClick={() => {
                  void models.refetch();
                }}
              >
                Try again
              </Button>
            }
          />
        ) : (
          <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
            {models.data.models.map((m) => (
              <Card key={m.key}>
                <CardHeader>
                  <CardHeading>
                    <CardTitle>{m.title}</CardTitle>
                    <CardDescription>{m.summary}</CardDescription>
                  </CardHeading>
                </CardHeader>
                <CardContent className="type-small text-foreground-muted">
                  {m.parameters.length} parameters · up to {m.horizon.maximum} {m.horizon.unit}s ·
                  version {m.version}
                </CardContent>
                <CardFooter>
                  <Button size="sm" asChild>
                    <Link to={`/scenario-lab/new/${m.key}`}>Configure</Link>
                  </Button>
                </CardFooter>
              </Card>
            ))}
          </div>
        )}
      </section>
      <Card>
        <CardHeader>
          <CardHeading>
            <CardTitle>Saved scenarios</CardTitle>
            <CardDescription>
              Stored with their model version, assumptions and inputs, so they can be recomputed.
              There are no accounts yet: everyone using this instance sees them.
            </CardDescription>
          </CardHeading>
        </CardHeader>
        <CardContent className="flex flex-col gap-2">
          {saved.isPending ? (
            <Skeleton className="h-24 w-full" />
          ) : saved.isError ? (
            <ErrorState density="compact" title="Could not load saved scenarios" />
          ) : items.length === 0 ? (
            <EmptyState
              density="compact"
              title="No saved scenarios"
              description="Configure a model above and save it to keep it here."
            />
          ) : (
            <ul className="flex flex-col divide-y divide-border-subtle">
              {items.map((item) => (
                <li
                  key={item.id}
                  className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2 text-sm"
                >
                  <Link
                    to={`/scenario-lab/${item.id}`}
                    className="font-medium text-accent hover:underline focus-visible:focus-ring"
                  >
                    {item.name}
                  </Link>
                  <span className="text-foreground-muted">
                    {item.model_title} v{item.model_version}
                  </span>
                  {item.country_codes.length > 0 ? (
                    <Badge tone="outline">{item.country_codes.join(", ")}</Badge>
                  ) : null}
                  {item.industry ? <Badge tone="outline">{item.industry}</Badge> : null}
                  {item.headline_base_peak !== null ? (
                    <span className="font-mono text-xs text-foreground-muted">
                      base peak {formatMetric(item.headline_base_peak, "%")}
                    </span>
                  ) : null}
                  <span className="ml-auto type-small text-foreground-subtle">
                    {formatDateTime(item.created_at)}
                  </span>
                </li>
              ))}
            </ul>
          )}
          {saved.hasNextPage ? (
            <Button
              size="sm"
              variant="secondary"
              disabled={saved.isFetchingNextPage}
              onClick={() => {
                void saved.fetchNextPage();
              }}
            >
              Show more
            </Button>
          ) : null}
        </CardContent>
      </Card>
    </PageContainer>
  );
}
