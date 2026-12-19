const number = new Intl.NumberFormat("en", { maximumFractionDigits: 2 });

/** A metric value with a sign for changes (e.g. "+2.4%"); levels have no sign. */
export function formatMetric(value: number, unit: string): string {
  const isChange = unit.startsWith("%") && unit !== "% of inputs";
  const shown = number.format(value);
  const signed = isChange && value > 0 ? `+${shown}` : shown;
  return unit.startsWith("%") ? `${signed}%` : `${signed} ${unit}`;
}

export function formatParameter(value: number, unit: string): string {
  const shown = number.format(value);
  if (unit === "%") return `${shown}%`;
  if (unit === "ratio") return shown;
  return `${shown} ${value === 1 && unit.endsWith("s") ? unit.slice(0, -1) : unit}`;
}

export function periodLabel(period: number, unit: string): string {
  if (period === 0) return "Baseline";
  return `${unit === "week" ? "Week" : "Month"} ${String(period)}`;
}

export const CASE_LABELS = { best: "Best case", base: "Base case", worst: "Worst case" } as const;
