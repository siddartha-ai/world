import type { CaseResult, MetricSpec, ParameterSpec, ScenarioResults, SensitivityRow } from "./api";
import { ticks } from "./chart-scale";
import { CASE_LABELS, formatMetric, formatParameter, periodLabel } from "./format";

const W = 640;
const H = 240;
const PAD = { top: 12, right: 16, bottom: 28, left: 64 };

function extent(values: number[]): [number, number] {
  let lo = Math.min(0, ...values);
  let hi = Math.max(0, ...values);
  if (lo === hi) {
    lo -= 1;
    hi += 1;
  }
  const pad = (hi - lo) * 0.08;
  return [lo - (lo < 0 ? pad : 0), hi + (hi > 0 ? pad : 0)];
}

function caseByName(results: ScenarioResults, name: CaseResult["case"]) {
  return results.cases.find((c) => c.case === name);
}

/** Base case as a line, best to worst as a shaded band, with the zero line marked. */
export function CaseChart({ results, metric }: { results: ScenarioResults; metric: MetricSpec }) {
  const base = caseByName(results, "base")?.series[metric.key] ?? [];
  const best = caseByName(results, "best")?.series[metric.key] ?? [];
  const worst = caseByName(results, "worst")?.series[metric.key] ?? [];
  const n = base.length;
  const [lo, hi] = extent([...base, ...best, ...worst]);
  const x = (i: number) => PAD.left + (n <= 1 ? 0 : (i / (n - 1)) * (W - PAD.left - PAD.right));
  const y = (v: number) => PAD.top + ((hi - v) / (hi - lo)) * (H - PAD.top - PAD.bottom);
  const line = (points: number[]) =>
    points.map((v, i) => `${i === 0 ? "M" : "L"}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join("");
  const upper = base.map((_, i) => Math.max(best[i] ?? 0, worst[i] ?? 0));
  const lower = base.map((_, i) => Math.min(best[i] ?? 0, worst[i] ?? 0));
  const band =
    upper.map((v, i) => `${i === 0 ? "M" : "L"}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join("") +
    lower
      .map((v, i) => [i, v] as const)
      .reverse()
      .map(([i, v]) => `L${x(i).toFixed(1)},${y(v).toFixed(1)}`)
      .join("") +
    "Z";
  const last = n - 1;
  const slot = n <= 1 ? W : (W - PAD.left - PAD.right) / (n - 1);
  const summary = caseByName(results, "base")?.summary[metric.key];
  const label = `${metric.label}, ${metric.unit}: base case peaks at ${summary ? formatMetric(summary.peak, metric.unit) : "n/a"} in ${summary ? periodLabel(summary.peak_period, results.period_unit).toLowerCase() : "n/a"}; band from best to worst case. Hypothetical.`;

  return (
    <figure className="flex flex-col gap-2">
      <svg
        viewBox={`0 0 ${String(W)} ${String(H)}`}
        role="img"
        aria-label={label}
        className="w-full"
      >
        {ticks(lo, hi).map((t) => (
          <g key={t}>
            <line
              x1={PAD.left}
              x2={W - PAD.right}
              y1={y(t)}
              y2={y(t)}
              className="stroke-chart-grid"
            />
            <text
              x={PAD.left - 6}
              y={y(t) + 4}
              textAnchor="end"
              className="fill-foreground-subtle text-2xs"
            >
              {formatMetric(t, metric.unit)}
            </text>
          </g>
        ))}
        <line x1={PAD.left} x2={W - PAD.right} y1={y(0)} y2={y(0)} className="stroke-chart-axis" />
        <path d={band} className="fill-chart-1 opacity-20" />
        <path
          d={line(best)}
          className="fill-none stroke-chart-1 opacity-70"
          strokeWidth={1.5}
          strokeDasharray="2 3"
        />
        <path
          d={line(worst)}
          className="fill-none stroke-chart-1 opacity-70"
          strokeWidth={1.5}
          strokeDasharray="6 3"
        />
        <path d={line(base)} className="fill-none stroke-chart-1" strokeWidth={2.5} />
        {[0, Math.floor(last / 2), last]
          .filter((v, i, all) => all.indexOf(v) === i)
          .map((i) => (
            <text
              key={i}
              x={x(i)}
              y={H - 8}
              textAnchor={i === 0 ? "start" : i === last ? "end" : "middle"}
              className="fill-foreground-subtle text-2xs"
            >
              {periodLabel(i, results.period_unit)}
            </text>
          ))}
        {base.map((v, i) => (
          <rect
            key={i}
            x={x(i) - slot / 2}
            y={PAD.top}
            width={slot}
            height={H - PAD.top - PAD.bottom}
            className="fill-transparent"
          >
            <title>
              {`${periodLabel(i, results.period_unit)}: base ${formatMetric(v, metric.unit)}, best ${formatMetric(best[i] ?? 0, metric.unit)}, worst ${formatMetric(worst[i] ?? 0, metric.unit)}`}
            </title>
          </rect>
        ))}
      </svg>
      <figcaption className="flex flex-wrap gap-x-4 gap-y-1 type-small text-foreground-muted">
        <span className="flex items-center gap-1.5">
          <svg width="20" height="6" aria-hidden="true">
            <line x1="0" x2="20" y1="3" y2="3" className="stroke-chart-1" strokeWidth={2.5} />
          </svg>
          {CASE_LABELS.base}
        </span>
        <span className="flex items-center gap-1.5">
          <svg width="20" height="6" aria-hidden="true">
            <line
              x1="0"
              x2="20"
              y1="3"
              y2="3"
              className="stroke-chart-1"
              strokeWidth={1.5}
              strokeDasharray="2 3"
            />
          </svg>
          {CASE_LABELS.best}
        </span>
        <span className="flex items-center gap-1.5">
          <svg width="20" height="6" aria-hidden="true">
            <line
              x1="0"
              x2="20"
              y1="3"
              y2="3"
              className="stroke-chart-1"
              strokeWidth={1.5}
              strokeDasharray="6 3"
            />
          </svg>
          {CASE_LABELS.worst}
        </span>
        <span>Shaded: range between best and worst case, not a confidence interval.</span>
      </figcaption>
    </figure>
  );
}

/** Peak value of one metric in each case, as horizontal bars from zero. */
export function CaseBars({ results, metric }: { results: ScenarioResults; metric: MetricSpec }) {
  const rows = (["best", "base", "worst"] as const).map((name) => ({
    name,
    peak: caseByName(results, name)?.summary[metric.key]?.peak ?? 0,
  }));
  const max = Math.max(...rows.map((r) => Math.abs(r.peak)), 1e-9);
  const hasNegative = rows.some((r) => r.peak < 0);
  const hasPositive = rows.some((r) => r.peak > 0);
  const zero = hasNegative && hasPositive ? 50 : hasNegative ? 100 : 0;
  const scale = hasNegative && hasPositive ? 50 : 100;
  return (
    <ul className="flex flex-col gap-2" aria-label={`Peak ${metric.label} by case`}>
      {rows.map((row) => {
        const width = (Math.abs(row.peak) / max) * scale;
        const left = row.peak < 0 ? zero - width : zero;
        return (
          <li key={row.name} className="grid grid-cols-[6rem_1fr_5rem] items-center gap-2 text-sm">
            <span className="text-foreground-muted">{CASE_LABELS[row.name]}</span>
            <span className="relative h-4 rounded-sm bg-surface-2">
              <span
                className={
                  row.name === "base"
                    ? "absolute inset-y-0 rounded-sm bg-chart-1"
                    : "absolute inset-y-0 rounded-sm bg-chart-1 opacity-50"
                }
                style={{ left: `${String(left)}%`, width: `${String(width)}%` }}
              />
            </span>
            <span className="text-right font-mono text-xs text-foreground">
              {formatMetric(row.peak, metric.unit)}
            </span>
          </li>
        );
      })}
    </ul>
  );
}

/** One-at-a-time sensitivity of the headline metric's peak, largest swing first. */
export function Tornado({
  rows,
  parameters,
  metric,
  baseline,
}: {
  rows: SensitivityRow[];
  parameters: ParameterSpec[];
  metric: MetricSpec;
  baseline: number;
}) {
  const all = rows.flatMap((r) => [r.headline_at_low, r.headline_at_high]).concat(baseline);
  const lo = Math.min(...all);
  const hi = Math.max(...all);
  const span = hi - lo || 1;
  const pos = (v: number) => ((v - lo) / span) * 100;
  return (
    <div className="flex flex-col gap-2">
      <ul className="flex flex-col gap-2">
        {rows.map((row) => {
          const p = parameters.find((x) => x.key === row.parameter);
          const a = Math.min(row.headline_at_low, row.headline_at_high);
          const b = Math.max(row.headline_at_low, row.headline_at_high);
          return (
            <li
              key={row.parameter}
              className="grid grid-cols-[minmax(8rem,14rem)_1fr] items-center gap-3 text-sm"
            >
              <span className="truncate text-foreground-muted" title={p?.label}>
                {p?.label ?? row.parameter}
              </span>
              <span className="flex flex-col gap-0.5">
                <span className="relative h-3 rounded-sm bg-surface-2">
                  <span
                    className="absolute inset-y-0 rounded-sm bg-chart-2"
                    style={{
                      left: `${String(pos(a))}%`,
                      width: `${String(Math.max(pos(b) - pos(a), 0.5))}%`,
                    }}
                  />
                  <span
                    className="absolute -inset-y-0.5 w-px bg-foreground"
                    style={{ left: `${String(pos(baseline))}%` }}
                  />
                </span>
                <span className="type-small text-foreground-subtle">
                  {row.swing === 0
                    ? "No effect on this metric"
                    : `${p ? formatParameter(row.low, p.unit) : String(row.low)}: ${formatMetric(row.headline_at_low, metric.unit)} · ${p ? formatParameter(row.high, p.unit) : String(row.high)}: ${formatMetric(row.headline_at_high, metric.unit)}`}
                </span>
              </span>
            </li>
          );
        })}
      </ul>
      <p className="type-small text-foreground-subtle">
        Each bar varies one parameter across its range with the others at their values. The vertical
        line is the base case peak ({formatMetric(baseline, metric.unit)}).
      </p>
    </div>
  );
}
