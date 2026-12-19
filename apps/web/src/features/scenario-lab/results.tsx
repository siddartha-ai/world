import { Download, FlaskConical } from "lucide-react";
import { useId, useState } from "react";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardActions,
  CardContent,
  CardDescription,
  CardHeader,
  CardHeading,
  CardTitle,
} from "@/components/ui/card";
import type { ScenarioRun } from "./api";
import { CaseBars, CaseChart, Tornado } from "./charts";
import { downloadText, fileStem, scenarioCsv, scenarioMarkdown, type ReportMeta } from "./export";
import { CASE_LABELS, formatMetric, periodLabel } from "./format";

/** Always shown above results: what they are and what they are not. */
export function HypotheticalBanner({ text }: { text: string }) {
  return (
    <div
      role="note"
      className="flex items-start gap-2 rounded-md border border-warning bg-warning-subtle px-3 py-2 text-sm text-foreground"
    >
      <FlaskConical aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-warning" />
      <p>
        <strong className="font-semibold">Hypothetical, not a forecast.</strong> {text}
      </p>
    </div>
  );
}

export function ExportButtons({ run, meta }: { run: ScenarioRun; meta: ReportMeta }) {
  const stem = fileStem(meta.name, run.model.key);
  return (
    <div className="flex flex-wrap gap-2">
      <Button
        size="sm"
        variant="secondary"
        onClick={() => {
          downloadText(`${stem}.md`, scenarioMarkdown(run, meta), "text/markdown");
        }}
      >
        <Download aria-hidden="true" />
        Report (Markdown)
      </Button>
      <Button
        size="sm"
        variant="secondary"
        onClick={() => {
          downloadText(`${stem}.csv`, scenarioCsv(run, meta), "text/csv");
        }}
      >
        <Download aria-hidden="true" />
        Series (CSV)
      </Button>
      <Button
        size="sm"
        variant="secondary"
        onClick={() => {
          downloadText(
            `${stem}.json`,
            JSON.stringify({ ...meta, ...run }, null, 2),
            "application/json",
          );
        }}
      >
        <Download aria-hidden="true" />
        Full run (JSON)
      </Button>
    </div>
  );
}

/** Charts, case comparison, sensitivity, assumptions and provenance for one run. */
export function ResultsPanel({ run, meta }: { run: ScenarioRun; meta: ReportMeta }) {
  const { model, results } = run;
  const [metricKey, setMetricKey] = useState(results.headline_metric);
  const metric =
    model.metrics.find((m) => m.key === metricKey) ??
    model.metrics.find((m) => m.key === results.headline_metric);
  const headline = model.metrics.find((m) => m.key === results.headline_metric);
  const metricId = useId();
  const base = results.cases.find((c) => c.case === "base");
  if (!metric || !headline || !base) return null;
  const baseline = base.summary[headline.key]?.peak ?? 0;
  const cell = "border-b border-border-subtle px-2 py-1.5 text-left align-top";

  return (
    <div className="flex flex-col gap-4">
      <HypotheticalBanner text={run.disclaimer} />
      <Card>
        <CardHeader>
          <CardHeading>
            <CardTitle>Over time</CardTitle>
            <CardDescription>{metric.description}</CardDescription>
          </CardHeading>
          <CardActions>
            <label htmlFor={metricId} className="sr-only">
              Metric
            </label>
            <select
              id={metricId}
              value={metric.key}
              onChange={(e) => {
                setMetricKey(e.target.value);
              }}
              className="h-8 rounded-md border border-border bg-surface-1 px-2 text-sm text-foreground focus-visible:focus-ring"
            >
              {model.metrics.map((m) => (
                <option key={m.key} value={m.key}>
                  {m.label}
                  {m.key === results.headline_metric ? " (headline)" : ""}
                </option>
              ))}
            </select>
          </CardActions>
        </CardHeader>
        <CardContent className="flex flex-col gap-4">
          <CaseChart results={results} metric={metric} />
          <div className="flex flex-col gap-2">
            <h3 className="text-sm font-semibold text-foreground">Peak by case</h3>
            <CaseBars results={results} metric={metric} />
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardHeading>
            <CardTitle>Case comparison</CardTitle>
            <CardDescription>
              Peak (furthest from baseline) and final value of every metric.
            </CardDescription>
          </CardHeading>
        </CardHeader>
        <CardContent className="overflow-x-auto">
          <table className="w-full min-w-lg border-collapse text-sm">
            <caption className="sr-only">Peak and final values by case</caption>
            <thead>
              <tr>
                <th scope="col" className={`${cell} text-foreground-muted`}>
                  Metric
                </th>
                {results.cases.map((c) => (
                  <th key={c.case} scope="col" className={`${cell} text-foreground-muted`}>
                    {CASE_LABELS[c.case]}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {model.metrics.map((m) => (
                <tr key={m.key}>
                  <th scope="row" className={`${cell} font-normal text-foreground`}>
                    {m.label}
                    <span className="block type-small text-foreground-subtle">{m.unit}</span>
                  </th>
                  {results.cases.map((c) => {
                    const s = c.summary[m.key];
                    return (
                      <td key={c.case} className={`${cell} font-mono text-xs text-foreground`}>
                        {s ? (
                          <>
                            {formatMetric(s.peak, m.unit)}
                            <span className="block text-foreground-subtle">
                              {periodLabel(s.peak_period, results.period_unit)}; final{" "}
                              {formatMetric(s.final, m.unit)}
                            </span>
                          </>
                        ) : null}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardHeading>
            <CardTitle>Sensitivity: {headline.label}</CardTitle>
            <CardDescription>Which parameter ranges move the headline peak most.</CardDescription>
          </CardHeading>
        </CardHeader>
        <CardContent>
          {results.sensitivity.length > 0 ? (
            <Tornado
              rows={results.sensitivity}
              parameters={model.parameters}
              metric={headline}
              baseline={baseline}
            />
          ) : (
            <p className="text-sm text-foreground-muted">
              Every range is a single value, so there is nothing to vary.
            </p>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardHeading>
            <CardTitle>Model and assumptions</CardTitle>
            <CardDescription>
              {model.title}, version {model.version}. {model.summary}
            </CardDescription>
          </CardHeading>
        </CardHeader>
        <CardContent className="flex flex-col gap-3 text-sm">
          <div>
            <h3 className="font-semibold text-foreground">Assumptions</h3>
            <ul className="mt-1 list-disc pl-5 text-foreground-muted">
              {model.assumptions.map((a) => (
                <li key={a}>{a}</li>
              ))}
            </ul>
          </div>
          <div>
            <h3 className="font-semibold text-foreground">Formulas</h3>
            <ul className="mt-1 flex flex-col gap-1">
              {model.formulas.map((f) => (
                <li key={f}>
                  <code className="font-mono text-xs text-foreground-muted">{f}</code>
                </li>
              ))}
            </ul>
          </div>
          <p className="type-small break-all text-foreground-subtle">
            Input hash (SHA-256): <code className="font-mono">{run.input_hash}</code>
          </p>
          <ExportButtons run={run} meta={meta} />
        </CardContent>
      </Card>
    </div>
  );
}
