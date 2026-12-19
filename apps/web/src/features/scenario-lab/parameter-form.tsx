import { X } from "lucide-react";
import { useId } from "react";
import { Badge } from "@/components/ui/badge";
import { useCountries } from "@/features/shell";
import { cn } from "@/lib/utils";
import type { ParameterSpec, ScenarioModel } from "./api";
import { MAX_COUNTRIES, type Draft, type DraftValue } from "./draft";

const input =
  "h-8 w-full rounded-md border border-border bg-surface-1 px-2 text-sm text-foreground focus-visible:focus-ring aria-invalid:border-danger";

function NumberField({
  label,
  value,
  onChange,
  step,
  invalid,
  describedBy,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  step: number;
  invalid: boolean;
  describedBy?: string;
}) {
  const id = useId();
  return (
    <div className="flex min-w-0 flex-col gap-0.5">
      <label htmlFor={id} className="type-small text-foreground-subtle">
        {label}
      </label>
      <input
        id={id}
        type="number"
        inputMode="decimal"
        step={step}
        value={value}
        aria-invalid={invalid || undefined}
        aria-describedby={describedBy}
        onChange={(e) => {
          onChange(e.target.value);
        }}
        className={input}
      />
    </div>
  );
}

function ParameterRow({
  spec,
  value,
  error,
  onChange,
}: {
  spec: ParameterSpec;
  value: DraftValue;
  error: string | undefined;
  onChange: (next: DraftValue) => void;
}) {
  const helpId = useId();
  const unit = spec.unit === "ratio" ? "" : ` (${spec.unit})`;
  return (
    <fieldset className="flex flex-col gap-1.5 rounded-md border border-border-subtle p-3">
      <legend className="px-1 text-sm font-medium text-foreground">
        {spec.label}
        {unit}
      </legend>
      <p id={helpId} className="type-small text-foreground-muted">
        {spec.description} Allowed {String(spec.minimum)} to {String(spec.maximum)}; the{" "}
        {spec.worse_when} end of the range is treated as unfavourable.
      </p>
      <div className="grid grid-cols-3 gap-2">
        <NumberField
          label="Low"
          value={value.low}
          step={spec.step}
          invalid={Boolean(error)}
          describedBy={helpId}
          onChange={(low) => {
            onChange({ ...value, low });
          }}
        />
        <NumberField
          label="Value"
          value={value.value}
          step={spec.step}
          invalid={Boolean(error)}
          describedBy={helpId}
          onChange={(v) => {
            onChange({ ...value, value: v });
          }}
        />
        <NumberField
          label="High"
          value={value.high}
          step={spec.step}
          invalid={Boolean(error)}
          describedBy={helpId}
          onChange={(high) => {
            onChange({ ...value, high });
          }}
        />
      </div>
      {error ? (
        <p role="alert" className="type-small text-danger">
          {error}
        </p>
      ) : null}
    </fieldset>
  );
}

/** Horizon, geography, industry and every parameter with its plausible range. */
export function ParameterForm({
  model,
  industries,
  draft,
  errors,
  onChange,
}: {
  model: ScenarioModel;
  industries: string[];
  draft: Draft;
  errors: Record<string, string>;
  onChange: (next: Draft) => void;
}) {
  const countries = useCountries();
  const horizonId = useId();
  const countryId = useId();
  const industryId = useId();
  const options = (countries.data ?? []).filter((c) => !draft.countries.includes(c.code));
  const groups = [
    { key: "shock", title: "Shock" },
    { key: "assumption", title: "Model assumptions" },
  ] as const;

  return (
    <div className="flex flex-col gap-4">
      <div className="grid gap-3 sm:grid-cols-3">
        <div className="flex flex-col gap-0.5">
          <label htmlFor={horizonId} className="type-small text-foreground-subtle">
            Time horizon ({model.horizon.unit}s)
          </label>
          <input
            id={horizonId}
            type="number"
            min={model.horizon.minimum}
            max={model.horizon.maximum}
            step={1}
            value={draft.horizon}
            aria-invalid={Boolean(errors.horizon) || undefined}
            onChange={(e) => {
              onChange({ ...draft, horizon: e.target.value });
            }}
            className={input}
          />
          {errors.horizon ? (
            <span role="alert" className="type-small text-danger">
              {errors.horizon}
            </span>
          ) : null}
        </div>
        <div className="flex flex-col gap-0.5">
          <label htmlFor={countryId} className="type-small text-foreground-subtle">
            Countries (up to {MAX_COUNTRIES})
          </label>
          <select
            id={countryId}
            value=""
            disabled={draft.countries.length >= MAX_COUNTRIES}
            onChange={(e) => {
              if (e.target.value)
                onChange({ ...draft, countries: [...draft.countries, e.target.value] });
            }}
            className={input}
          >
            <option value="">Add a country…</option>
            {options.map((c) => (
              <option key={c.code} value={c.code}>
                {c.name}
              </option>
            ))}
          </select>
        </div>
        <div className="flex flex-col gap-0.5">
          <label htmlFor={industryId} className="type-small text-foreground-subtle">
            Industry
          </label>
          <select
            id={industryId}
            value={draft.industry}
            onChange={(e) => {
              onChange({ ...draft, industry: e.target.value });
            }}
            className={input}
          >
            <option value="">None selected</option>
            {industries.map((name) => (
              <option key={name} value={name}>
                {name.charAt(0).toUpperCase() + name.slice(1)}
              </option>
            ))}
          </select>
        </div>
      </div>
      {draft.countries.length > 0 ? (
        <div className="flex flex-wrap gap-2">
          {draft.countries.map((code) => {
            const name = countries.data?.find((c) => c.code === code)?.name ?? code;
            return (
              <Badge key={code} tone="neutral">
                {name}
                <button
                  type="button"
                  className="ml-1 rounded-sm focus-visible:focus-ring"
                  aria-label={`Remove ${name}`}
                  onClick={() => {
                    onChange({ ...draft, countries: draft.countries.filter((c) => c !== code) });
                  }}
                >
                  <X aria-hidden="true" className="size-3" />
                </button>
              </Badge>
            );
          })}
        </div>
      ) : null}
      <p className="type-small text-foreground-muted">
        Countries and industry label the scenario and choose which recorded events are shown beside
        it. They do not change the numbers: WorldNexus has no cost or trade data to set parameters
        from, so set the shares below for the place and industry you have in mind.
      </p>
      {groups.map((group) => {
        const params = model.parameters.filter((p) => p.group === group.key);
        if (params.length === 0) return null;
        return (
          <section key={group.key} className="flex flex-col gap-2" aria-label={group.title}>
            <h3 className={cn("text-sm font-semibold text-foreground")}>{group.title}</h3>
            <div className="grid gap-3">
              {params.map((p) => (
                <ParameterRow
                  key={p.key}
                  spec={p}
                  value={draft.values[p.key] ?? { value: "", low: "", high: "" }}
                  error={errors[p.key]}
                  onChange={(next) => {
                    onChange({ ...draft, values: { ...draft.values, [p.key]: next } });
                  }}
                />
              ))}
            </div>
          </section>
        );
      })}
    </div>
  );
}
