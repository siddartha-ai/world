import type { ParameterSpec, ScenarioModel, ScenarioRequest } from "./api";

/** One parameter as typed in the form: text, so half-typed numbers survive. */
export interface DraftValue {
  value: string;
  low: string;
  high: string;
}

export interface Draft {
  horizon: string;
  values: Record<string, DraftValue>;
  countries: string[];
  industry: string;
}

export const MAX_COUNTRIES = 4;

export function defaultDraft(model: ScenarioModel): Draft {
  return {
    horizon: String(model.horizon.default),
    values: Object.fromEntries(
      model.parameters.map((p) => [
        p.key,
        { value: String(p.default), low: String(p.default_low), high: String(p.default_high) },
      ]),
    ),
    countries: [],
    industry: "",
  };
}

/** A draft from stored inputs (to start a new scenario from a saved one). */
export function draftFromInputs(
  model: ScenarioModel,
  horizon: number,
  inputs: Record<string, { value: number; low: number; high: number }>,
  countries: string[],
  industry: string | null,
): Draft {
  const base = defaultDraft(model);
  for (const [key, given] of Object.entries(inputs)) {
    if (key in base.values) {
      base.values[key] = {
        value: String(given.value),
        low: String(given.low),
        high: String(given.high),
      };
    }
  }
  return { ...base, horizon: String(horizon), countries, industry: industry ?? "" };
}

function parse(text: string): number | null {
  if (text.trim() === "") return null;
  const n = Number(text);
  return Number.isFinite(n) ? n : null;
}

/** The first problem with one parameter's value and range, or null. Mirrors the API's checks. */
export function parameterError(p: ParameterSpec, draft: DraftValue | undefined): string | null {
  if (!draft) return "Missing";
  const numbers = { value: parse(draft.value), low: parse(draft.low), high: parse(draft.high) };
  for (const [name, n] of Object.entries(numbers)) {
    if (n === null) return `Enter a number for ${name}`;
    if (n < p.minimum || n > p.maximum) {
      return `${name} must be ${String(p.minimum)} to ${String(p.maximum)}`;
    }
    if (p.integer && !Number.isInteger(n)) return `${name} must be a whole number`;
  }
  const { value, low, high } = numbers as { value: number; low: number; high: number };
  if (!(low <= value && value <= high)) return "Low ≤ value ≤ high";
  return null;
}

export function horizonError(model: ScenarioModel, text: string): string | null {
  const n = parse(text);
  const { minimum, maximum, unit } = model.horizon;
  if (n === null || !Number.isInteger(n) || n < minimum || n > maximum) {
    return `${String(minimum)} to ${String(maximum)} ${unit}s`;
  }
  return null;
}

export function draftErrors(model: ScenarioModel, draft: Draft): Record<string, string> {
  const errors: Record<string, string> = {};
  const horizon = horizonError(model, draft.horizon);
  if (horizon) errors.horizon = horizon;
  for (const p of model.parameters) {
    const error = parameterError(p, draft.values[p.key]);
    if (error) errors[p.key] = error;
  }
  return errors;
}

/** The API request for a valid draft, or null while anything is invalid. */
export function toRequest(model: ScenarioModel, draft: Draft): ScenarioRequest | null {
  if (Object.keys(draftErrors(model, draft)).length > 0) return null;
  return {
    model_key: model.key,
    model_version: model.version,
    horizon: Number(draft.horizon),
    inputs: Object.fromEntries(
      model.parameters.map((p) => {
        const v = draft.values[p.key] as DraftValue; // draftErrors checked every key
        return [p.key, { value: Number(v.value), low: Number(v.low), high: Number(v.high) }];
      }),
    ),
    country_codes: draft.countries,
    industry: draft.industry || null,
  };
}
