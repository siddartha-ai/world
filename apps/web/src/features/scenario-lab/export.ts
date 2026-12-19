import type { ScenarioRun } from "./api";
import { CASE_LABELS, formatMetric, formatParameter } from "./format";

export interface ReportMeta {
  name?: string;
  notes?: string | null;
  id?: string;
  createdAt?: string;
  reproduced?: boolean | null;
}

function csvCell(value: string | number): string {
  const text = String(value);
  // Quote anything with a delimiter, quote or newline; neutralise spreadsheet formulas.
  const safe = /^[=+\-@\t\r]/.test(text) && typeof value === "string" ? `'${text}` : text;
  return /[",\n\r]/.test(safe) ? `"${safe.replaceAll('"', '""')}"` : safe;
}

/** Every case, metric and period as rows (long format). */
export function scenarioCsv(run: ScenarioRun, meta: ReportMeta = {}): string {
  const header = [
    "scenario",
    "model",
    "model_version",
    "hypothetical",
    "case",
    "metric",
    "unit",
    "period",
    "period_unit",
    "value",
  ];
  const rows = [header.join(",")];
  const units = new Map(run.model.metrics.map((m) => [m.key, m.unit]));
  for (const c of run.results.cases) {
    for (const [metric, points] of Object.entries(c.series)) {
      points.forEach((value, period) => {
        rows.push(
          [
            meta.name ?? "unsaved",
            run.model.key,
            run.model.version,
            "true",
            c.case,
            metric,
            units.get(metric) ?? "",
            period,
            run.results.period_unit,
            value,
          ]
            .map(csvCell)
            .join(","),
        );
      });
    }
  }
  return `${rows.join("\n")}\n`;
}

function mdCell(text: string): string {
  return text.replaceAll("\\", "\\\\").replaceAll("|", "\\|").replaceAll(/\s+/g, " ").trim();
}

/** A readable report: inputs, results by case, sensitivity, assumptions and formulas. */
export function scenarioMarkdown(run: ScenarioRun, meta: ReportMeta = {}): string {
  const m = run.model;
  const lines: string[] = [];
  lines.push(`# ${mdCell(meta.name ?? `${m.title} (unsaved)`)}`, "");
  lines.push(`> **Hypothetical.** ${run.disclaimer}`, "");
  lines.push(`- Model: ${m.title} (\`${m.key}\` version ${String(m.version)})`);
  lines.push(`- Horizon: ${String(run.horizon)} ${run.results.period_unit}s`);
  lines.push(
    `- Countries: ${run.countries.length ? run.countries.map((c) => mdCell(c.name)).join(", ") : "none selected"}`,
  );
  lines.push(`- Industry: ${run.industry ?? "none selected"}`);
  lines.push(`- Input hash (SHA-256): \`${run.input_hash}\``);
  if (meta.id)
    lines.push(`- Saved scenario: \`${meta.id}\`${meta.createdAt ? `, ${meta.createdAt}` : ""}`);
  if (meta.reproduced !== undefined) {
    const status =
      meta.reproduced === null
        ? "model version no longer available"
        : meta.reproduced
          ? "yes"
          : "no, the stored results differ";
    lines.push(`- Reproduced from stored inputs: ${status}`);
  }
  if (meta.notes) lines.push("", mdCell(meta.notes));

  lines.push(
    "",
    "## Parameters",
    "",
    "| Parameter | Value | Range (low to high) |",
    "|---|---|---|",
  );
  for (const p of m.parameters) {
    const v = run.inputs[p.key];
    if (!v) continue;
    lines.push(
      `| ${mdCell(p.label)} | ${formatParameter(v.value, p.unit)} | ${formatParameter(v.low, p.unit)} to ${formatParameter(v.high, p.unit)} |`,
    );
  }

  lines.push(
    "",
    "## Results (peak change)",
    "",
    "| Metric | Best | Base | Worst |",
    "|---|---|---|---|",
  );
  const byCase = new Map(run.results.cases.map((c) => [c.case, c]));
  for (const metric of m.metrics) {
    const cell = (name: "best" | "base" | "worst") => {
      const s = byCase.get(name)?.summary[metric.key];
      return s ? formatMetric(s.peak, metric.unit) : "";
    };
    const headline = metric.key === run.results.headline_metric ? " (headline)" : "";
    lines.push(
      `| ${mdCell(metric.label)}${headline} | ${cell("best")} | ${cell("base")} | ${cell("worst")} |`,
    );
  }
  lines.push(
    "",
    `${CASE_LABELS.best} and ${CASE_LABELS.worst.toLowerCase()} put every parameter at the favourable or unfavourable end of its range.`,
  );

  const headline = m.metrics.find((x) => x.key === run.results.headline_metric);
  if (headline && run.results.sensitivity.length > 0) {
    lines.push(
      "",
      `## Sensitivity of ${mdCell(headline.label)} (peak)`,
      "",
      "| Parameter | At low | At high | Swing |",
      "|---|---|---|---|",
    );
    for (const row of run.results.sensitivity) {
      const label = m.parameters.find((p) => p.key === row.parameter)?.label ?? row.parameter;
      lines.push(
        `| ${mdCell(label)} | ${formatMetric(row.headline_at_low, headline.unit)} | ${formatMetric(row.headline_at_high, headline.unit)} | ${String(row.swing)} |`,
      );
    }
  }

  lines.push("", "## Assumptions", "", ...m.assumptions.map((a) => `- ${mdCell(a)}`));
  lines.push("", "## Formulas", "", ...m.formulas.map((f) => `- \`${f}\``), "");
  return lines.join("\n");
}

export function downloadText(filename: string, text: string, type: string): void {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

export function fileStem(name: string | undefined, modelKey: string): string {
  const base = (name ?? modelKey)
    .toLowerCase()
    .replaceAll(/[^a-z0-9]+/g, "-")
    .replaceAll(/^-|-$/g, "");
  return `${base || "scenario"}-hypothetical`;
}
