// Test input only: a made-up model and results shaped like the Scenario Lab API.
import type { SavedScenario, ScenarioModel, ScenarioRun } from "./api";

export const MODEL: ScenarioModel = {
  key: "fixture_shock",
  version: 1,
  title: "FIXTURE shock",
  summary: "FIXTURE: a test model.",
  headline_metric: "cost_pct",
  horizon: { unit: "month", minimum: 1, maximum: 12, default: 2 },
  parameters: [
    {
      key: "shock_pct",
      label: "Shock size",
      unit: "%",
      description: "FIXTURE shock.",
      minimum: 0,
      maximum: 100,
      default: 50,
      default_low: 30,
      default_high: 80,
      step: 1,
      worse_when: "higher",
      group: "shock",
      integer: false,
    },
    {
      key: "lag_months",
      label: "Lag",
      unit: "months",
      description: "FIXTURE lag.",
      minimum: 0,
      maximum: 6,
      default: 1,
      default_low: 0,
      default_high: 2,
      step: 1,
      worse_when: "lower",
      group: "assumption",
      integer: true,
    },
  ],
  metrics: [
    {
      key: "cost_pct",
      label: "Costs",
      unit: "% vs baseline",
      description: "FIXTURE costs.",
      worse_when: "higher",
    },
    {
      key: "supply_pct",
      label: "Supply",
      unit: "% vs baseline",
      description: "FIXTURE supply.",
      worse_when: "lower",
    },
  ],
  assumptions: ["FIXTURE assumption: everything is linear."],
  formulas: ["cost(t) = shock * share"],
  related_categories: ["energy"],
};

function summary(peak: number) {
  return { peak, peak_period: 1, final: peak / 2, mean: peak * 0.75 };
}

function scenarioCase(name: "best" | "base" | "worst", k: number) {
  return {
    case: name,
    parameters: { shock_pct: 50 * k, lag_months: 1 },
    series: { cost_pct: [0, 4 * k, 2 * k], supply_pct: [0, -2 * k, -1 * k] },
    summary: { cost_pct: summary(4 * k), supply_pct: summary(-2 * k) },
  };
}

export const RUN: ScenarioRun = {
  hypothetical: true,
  disclaimer: "FIXTURE disclaimer: not a forecast.",
  model: MODEL,
  horizon: 2,
  inputs: {
    shock_pct: { value: 50, low: 30, high: 80 },
    lag_months: { value: 1, low: 0, high: 2 },
  },
  countries: [],
  industry: null,
  input_hash: "a".repeat(64),
  results_hash: "b".repeat(64),
  results: {
    periods: [0, 1, 2],
    period_unit: "month",
    headline_metric: "cost_pct",
    cases: [scenarioCase("best", 0.5), scenarioCase("base", 1), scenarioCase("worst", 2)],
    sensitivity: [
      {
        parameter: "shock_pct",
        low: 30,
        high: 80,
        headline_at_low: 2.4,
        headline_at_high: 6.4,
        swing: 4,
      },
      {
        parameter: "lag_months",
        low: 0,
        high: 2,
        headline_at_low: 4,
        headline_at_high: 4,
        swing: 0,
      },
    ],
  },
};

export const SAVED: SavedScenario = {
  ...RUN,
  id: "0193d0f0-0000-7000-8000-0000000000aa",
  name: "FIXTURE saved | scenario",
  notes: "FIXTURE notes",
  created_at: "2026-01-20T12:00:00Z",
  countries: [{ code: "IN", name: "India" }],
  industry: "energy",
  reproduced: true,
};
