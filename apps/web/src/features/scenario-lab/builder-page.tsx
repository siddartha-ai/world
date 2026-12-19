import { ArrowLeft, FlaskConical, Save } from "lucide-react";
import { useEffect, useId, useMemo, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router";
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
import { PageContainer, PageHeader, useCountries } from "@/features/shell";
import { ApiError } from "@/lib/api";
import {
  useSaveScenario,
  useSavedScenario,
  useScenarioModels,
  useScenarioRun,
  type ScenarioModel,
} from "./api";
import { defaultDraft, draftErrors, draftFromInputs, toRequest, type Draft } from "./draft";
import { ObservationsPanel } from "./observations";
import { ParameterForm } from "./parameter-form";
import { ResultsPanel } from "./results";

const DEBOUNCE_MS = 300;

function useDebounced<T>(value: T, delay: number): T {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => {
      setDebounced(value);
    }, delay);
    return () => {
      clearTimeout(timer);
    };
  }, [value, delay]);
  return debounced;
}

/** /scenario-lab/new/:model, optionally ?from=<saved id> to start from a saved scenario. */
export function ScenarioBuilderPage() {
  const { model: modelKey = "" } = useParams();
  const [params] = useSearchParams();
  const from = params.get("from");
  const models = useScenarioModels();
  const source = useSavedScenario(from ?? "");
  const model = models.data?.models.find((m) => m.key === modelKey);

  let body;
  if (models.isPending || (from && source.isPending)) {
    body = <Skeleton className="h-96 w-full" />;
  } else if (models.isError) {
    body = <ErrorState title="Could not load the scenario models" />;
  } else if (!model) {
    body = (
      <EmptyState
        kind="no-results"
        title="Unknown scenario model"
        action={
          <Button size="sm" asChild>
            <Link to="/scenario-lab">All models</Link>
          </Button>
        }
      />
    );
  } else {
    const saved = from && source.data?.model.key === model.key ? source.data : null;
    const initial = saved
      ? draftFromInputs(
          model,
          saved.horizon,
          saved.inputs,
          saved.countries.map((c) => c.code),
          saved.industry,
        )
      : defaultDraft(model);
    body = (
      <Builder
        key={`${model.key}:${from ?? ""}`}
        model={model}
        industries={models.data.industries}
        initial={initial}
      />
    );
  }

  return (
    <PageContainer>
      <PageHeader
        title={model ? model.title : "Scenario Lab"}
        icon={<FlaskConical aria-hidden="true" />}
        description={model?.summary}
        actions={
          <Button size="sm" variant="ghost" asChild>
            <Link to="/scenario-lab">
              <ArrowLeft aria-hidden="true" />
              Scenario Lab
            </Link>
          </Button>
        }
      />
      {body}
    </PageContainer>
  );
}

function Builder({
  model,
  industries,
  initial,
}: {
  model: ScenarioModel;
  industries: string[];
  initial: Draft;
}) {
  const [draft, setDraft] = useState(initial);
  const errors = useMemo(() => draftErrors(model, draft), [model, draft]);
  const request = useMemo(() => toRequest(model, draft), [model, draft]);
  const run = useScenarioRun(useDebounced(request, DEBOUNCE_MS));
  const countries = useCountries();
  const selected = draft.countries.map((code) => ({
    code,
    name: countries.data?.find((c) => c.code === code)?.name ?? code,
  }));

  return (
    <div className="grid gap-4 xl:grid-cols-[minmax(0,30rem)_minmax(0,1fr)]">
      <div className="flex flex-col gap-4">
        <Card>
          <CardHeader>
            <CardHeading>
              <CardTitle>Parameters</CardTitle>
              <CardDescription>
                Defaults are placeholders that show how the model works, not estimates. Each range
                sets the best and worst cases and the sensitivity table.
              </CardDescription>
            </CardHeading>
          </CardHeader>
          <CardContent className="flex flex-col gap-4">
            <ParameterForm
              model={model}
              industries={industries}
              draft={draft}
              errors={errors}
              onChange={setDraft}
            />
            <Button
              size="sm"
              variant="ghost"
              onClick={() => {
                setDraft(defaultDraft(model));
              }}
            >
              Reset to defaults
            </Button>
          </CardContent>
        </Card>
        <SaveForm request={request} />
        <ObservationsPanel countries={selected} categories={model.related_categories} />
      </div>
      <div className="flex min-w-0 flex-col gap-4" aria-live="polite" aria-busy={run.isFetching}>
        {request === null ? (
          <EmptyState
            title="Fix the highlighted parameters"
            description="Results appear when every value is a number inside its allowed range, with low ≤ value ≤ high."
          />
        ) : run.isPending ? (
          <Skeleton className="h-96 w-full" />
        ) : run.isError ? (
          <ErrorState
            title="Could not compute the scenario"
            description={
              run.error instanceof ApiError ? run.error.message : "The API may be unavailable."
            }
          />
        ) : (
          <ResultsPanel run={run.data} meta={{}} />
        )}
      </div>
    </div>
  );
}

function SaveForm({ request }: { request: ReturnType<typeof toRequest> }) {
  const [name, setName] = useState("");
  const [notes, setNotes] = useState("");
  const save = useSaveScenario();
  const navigate = useNavigate();
  const nameId = useId();
  const notesId = useId();
  const field =
    "w-full rounded-md border border-border bg-surface-1 px-2 text-sm text-foreground focus-visible:focus-ring";

  return (
    <Card>
      <CardHeader>
        <CardHeading>
          <CardTitle>Save</CardTitle>
          <CardDescription>
            Stores the inputs, model version and results so the scenario can be reopened, recomputed
            and exported.
          </CardDescription>
        </CardHeading>
      </CardHeader>
      <CardContent>
        <form
          className="flex flex-col gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            if (!request || !name.trim()) return;
            save.mutate(
              { ...request, name: name.trim(), notes: notes.trim() || null },
              {
                onSuccess: (saved) => {
                  void navigate(`/scenario-lab/${saved.id}`);
                },
              },
            );
          }}
        >
          <label htmlFor={nameId} className="type-small text-foreground-subtle">
            Name
          </label>
          <input
            id={nameId}
            value={name}
            maxLength={120}
            required
            onChange={(e) => {
              setName(e.target.value);
            }}
            className={`${field} h-8`}
          />
          <label htmlFor={notesId} className="type-small text-foreground-subtle">
            Notes (optional)
          </label>
          <textarea
            id={notesId}
            value={notes}
            maxLength={1000}
            rows={2}
            onChange={(e) => {
              setNotes(e.target.value);
            }}
            className={`${field} py-1`}
          />
          {save.isError ? (
            <p role="alert" className="type-small text-danger">
              {save.error instanceof ApiError ? save.error.message : "Could not save."}
            </p>
          ) : null}
          <Button type="submit" size="sm" disabled={!request || !name.trim() || save.isPending}>
            <Save aria-hidden="true" />
            Save scenario
          </Button>
        </form>
      </CardContent>
    </Card>
  );
}
