import { defaultDraft, draftErrors, draftFromInputs, parameterError, toRequest } from "./draft";
import { MODEL } from "./fixtures";

describe("scenario drafts", () => {
  it("starts from the model defaults and builds a request", () => {
    const draft = defaultDraft(MODEL);
    expect(draft.horizon).toBe("2");
    expect(draftErrors(MODEL, draft)).toEqual({});
    expect(toRequest(MODEL, { ...draft, countries: ["IN"], industry: "energy" })).toEqual({
      model_key: "fixture_shock",
      model_version: 1,
      horizon: 2,
      inputs: {
        shock_pct: { value: 50, low: 30, high: 80 },
        lag_months: { value: 1, low: 0, high: 2 },
      },
      country_codes: ["IN"],
      industry: "energy",
    });
  });

  it("checks bounds, ordering, whole numbers and the horizon", () => {
    const [shock, lag] = MODEL.parameters;
    if (!shock || !lag) throw new Error("fixture");
    expect(parameterError(shock, { value: "", low: "1", high: "2" })).toMatch(/number for value/);
    expect(parameterError(shock, { value: "50", low: "30", high: "101" })).toMatch(/0 to 100/);
    expect(parameterError(shock, { value: "20", low: "30", high: "80" })).toMatch(/Low ≤ value/);
    expect(parameterError(lag, { value: "1.5", low: "0", high: "2" })).toMatch(/whole number/);
    expect(parameterError(shock, { value: "50", low: "50", high: "50" })).toBeNull();
    const bad = { ...defaultDraft(MODEL), horizon: "13" };
    expect(draftErrors(MODEL, bad)).toEqual({ horizon: "1 to 12 months" });
    expect(toRequest(MODEL, bad)).toBeNull();
  });

  it("restores a saved scenario's inputs", () => {
    const draft = draftFromInputs(
      MODEL,
      6,
      { shock_pct: { value: 10, low: 5, high: 20 }, unknown: { value: 1, low: 1, high: 1 } },
      ["JP"],
      null,
    );
    expect(draft.horizon).toBe("6");
    expect(draft.values.shock_pct).toEqual({ value: "10", low: "5", high: "20" });
    expect(draft.values.lag_months).toEqual({ value: "1", low: "0", high: "2" });
    expect(draft.values).not.toHaveProperty("unknown");
    expect(draft.countries).toEqual(["JP"]);
  });
});
