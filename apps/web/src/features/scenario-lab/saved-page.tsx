import { ArrowLeft, Copy, FlaskConical } from "lucide-react";
import { Link, useParams } from "react-router";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardHeading,
  CardTitle,
} from "@/components/ui/card";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { Skeleton } from "@/components/ui/skeleton";
import { PageContainer, PageHeader } from "@/features/shell";
import { ApiError } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { useSavedScenario, type SavedScenario } from "./api";
import { formatParameter } from "./format";
import { ObservationsPanel } from "./observations";
import { ResultsPanel } from "./results";

function ReproducedBadge({ reproduced }: { reproduced: boolean | null }) {
  if (reproduced === null) return <Badge tone="warning">Model version no longer available</Badge>;
  return reproduced ? (
    <Badge tone="success">Reproduced from stored inputs</Badge>
  ) : (
    <Badge tone="danger">Recomputed results differ from stored ones</Badge>
  );
}

/** /scenario-lab/:id: a stored scenario, recomputed to check it reproduces. */
export function SavedScenarioPage() {
  const { id = "" } = useParams();
  const scenario = useSavedScenario(id);

  return (
    <PageContainer>
      <PageHeader
        title={scenario.data?.name ?? "Saved scenario"}
        icon={<FlaskConical aria-hidden="true" />}
        description={
          scenario.data
            ? `${scenario.data.model.title}, version ${String(scenario.data.model.version)}. Saved ${formatDateTime(scenario.data.created_at)}.`
            : undefined
        }
        actions={
          <div className="flex gap-2">
            <Button size="sm" variant="ghost" asChild>
              <Link to="/scenario-lab">
                <ArrowLeft aria-hidden="true" />
                Scenario Lab
              </Link>
            </Button>
            {scenario.data ? (
              <Button size="sm" variant="secondary" asChild>
                <Link to={`/scenario-lab/new/${scenario.data.model.key}?from=${scenario.data.id}`}>
                  <Copy aria-hidden="true" />
                  Start from this
                </Link>
              </Button>
            ) : null}
          </div>
        }
      />
      {scenario.isPending ? (
        <Skeleton className="h-96 w-full" />
      ) : scenario.isError ? (
        scenario.error instanceof ApiError && scenario.error.status === 404 ? (
          <EmptyState kind="no-results" title="No saved scenario with this id" />
        ) : (
          <ErrorState title="Could not load the scenario" />
        )
      ) : (
        <Saved scenario={scenario.data} />
      )}
    </PageContainer>
  );
}

function Saved({ scenario }: { scenario: SavedScenario }) {
  return (
    <div className="grid gap-4 xl:grid-cols-[minmax(0,30rem)_minmax(0,1fr)]">
      <div className="flex flex-col gap-4">
        <Card>
          <CardHeader>
            <CardHeading>
              <CardTitle>Inputs</CardTitle>
              <CardDescription>
                {scenario.horizon} {scenario.results.period_unit}s
                {scenario.countries.length > 0
                  ? ` · ${scenario.countries.map((c) => c.name).join(", ")}`
                  : ""}
                {scenario.industry ? ` · ${scenario.industry}` : ""}
              </CardDescription>
            </CardHeading>
          </CardHeader>
          <CardContent className="flex flex-col gap-3 text-sm">
            <ReproducedBadge reproduced={scenario.reproduced} />
            {scenario.notes ? (
              <p className="whitespace-pre-line text-foreground-muted">{scenario.notes}</p>
            ) : null}
            <dl className="flex flex-col gap-1.5">
              {scenario.model.parameters.map((p) => {
                const v = scenario.inputs[p.key];
                if (!v) return null;
                return (
                  <div key={p.key} className="grid grid-cols-[1fr_auto] gap-2">
                    <dt className="text-foreground-muted">{p.label}</dt>
                    <dd className="text-right font-mono text-xs text-foreground">
                      {formatParameter(v.value, p.unit)}
                      <span className="block text-foreground-subtle">
                        {formatParameter(v.low, p.unit)} to {formatParameter(v.high, p.unit)}
                      </span>
                    </dd>
                  </div>
                );
              })}
            </dl>
          </CardContent>
        </Card>
        <ObservationsPanel
          countries={scenario.countries}
          categories={scenario.model.related_categories}
        />
      </div>
      <div className="min-w-0">
        <ResultsPanel
          run={scenario}
          meta={{
            name: scenario.name,
            notes: scenario.notes,
            id: scenario.id,
            createdAt: scenario.created_at,
            reproduced: scenario.reproduced,
          }}
        />
      </div>
    </div>
  );
}
