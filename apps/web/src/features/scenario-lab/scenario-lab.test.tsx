import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { envelope, mockApi, problem, systemRoutes } from "../../../tests/api-mock";
import { renderRoutes } from "../../../tests/render";
import { ScenarioBuilderPage } from "./builder-page";
import { MODEL, RUN, SAVED } from "./fixtures";
import { SavedScenarioPage } from "./saved-page";
import { ScenarioLabPage } from "./scenario-lab-page";

const pages = [
  { path: "/scenario-lab", element: <ScenarioLabPage /> },
  { path: "/scenario-lab/new/:model", element: <ScenarioBuilderPage /> },
  { path: "/scenario-lab/:id", element: <SavedScenarioPage /> },
];

const profile = {
  country: { code: "IN", alpha3: "IND", name: "India" },
  window_start: "2025-01-20T00:00:00Z",
  window_end: "2026-01-20T00:00:00Z",
  generated_at: "2026-01-20T00:00:00Z",
  overview: {
    total_events: 3,
    by_category: [
      { category: "energy", events: 2 },
      { category: "weather", events: 1 },
    ],
    first_event_at: null,
    last_updated_at: null,
    unavailable: [],
  },
  sections: [],
  timeline: [],
  related_countries: [],
  related_organizations: [],
};

function routes(extra: Parameters<typeof mockApi>[0] = {}) {
  const runs: unknown[] = [];
  const saves: unknown[] = [];
  const requested = mockApi({
    "/api/v1/countries": systemRoutes["/api/v1/countries"] ?? (() => envelope([])),
    "/api/v1/scenarios/models": () => envelope({ models: [MODEL], industries: ["energy"] }),
    "/api/v1/scenarios/run": async (_url, request) => {
      runs.push(await request.json());
      return envelope(RUN);
    },
    "/api/v1/scenarios": async (_url, request) => {
      if (request.method === "POST") {
        saves.push(await request.json());
        return envelope(SAVED, 201);
      }
      return envelope({ items: [], next_cursor: null });
    },
    [`/api/v1/scenarios/${SAVED.id}`]: () => envelope(SAVED),
    "/api/v1/countries/IN/profile": () => envelope(profile),
    ...extra,
  });
  return { runs, saves, requested };
}

describe("Scenario Lab", () => {
  it("lists the models and says when nothing is saved", async () => {
    routes();
    renderRoutes(pages, "/scenario-lab");
    expect(await screen.findByRole("heading", { name: "FIXTURE shock" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Configure" })).toHaveAttribute(
      "href",
      "/scenario-lab/new/fixture_shock",
    );
    expect(await screen.findByText("No saved scenarios")).toBeInTheDocument();
  });

  it("lists saved scenarios", async () => {
    routes({
      "/api/v1/scenarios": () =>
        envelope({
          items: [
            {
              id: SAVED.id,
              name: "FIXTURE saved",
              created_at: SAVED.created_at,
              model_key: MODEL.key,
              model_version: 1,
              model_title: MODEL.title,
              horizon: 2,
              period_unit: "month",
              country_codes: ["IN"],
              industry: "energy",
              headline_metric: "cost_pct",
              headline_base_peak: 4,
            },
          ],
          next_cursor: null,
        }),
    });
    renderRoutes(pages, "/scenario-lab");
    const link = await screen.findByRole("link", { name: "FIXTURE saved" });
    expect(link).toHaveAttribute("href", `/scenario-lab/${SAVED.id}`);
    expect(screen.getByText("base peak +4%")).toBeInTheDocument();
  });

  it("computes a scenario from the form and labels it hypothetical", async () => {
    const { runs } = routes();
    renderRoutes(pages, "/scenario-lab/new/fixture_shock");
    expect(await screen.findByText(/Hypothetical, not a forecast/)).toBeInTheDocument();
    expect(screen.getByText("FIXTURE disclaimer: not a forecast.")).toBeInTheDocument();
    expect(runs[0]).toMatchObject({
      model_key: "fixture_shock",
      horizon: 2,
      inputs: { shock_pct: { value: 50, low: 30, high: 80 } },
    });
    expect(screen.getByRole("img", { name: /Costs.*base case peaks at \+4%/ })).toBeInTheDocument();
    const peaks = within(screen.getByRole("list", { name: "Peak Costs by case" }));
    expect(peaks.getByText("+8%")).toBeInTheDocument();
    expect(screen.getByText("No effect on this metric")).toBeInTheDocument();
    expect(screen.getByText("FIXTURE assumption: everything is linear.")).toBeInTheDocument();
  });

  it("stops computing while a parameter is invalid", async () => {
    const user = userEvent.setup();
    const { runs } = routes();
    renderRoutes(pages, "/scenario-lab/new/fixture_shock");
    await screen.findByText(/Hypothetical, not a forecast/);
    const shock = within(screen.getByRole("group", { name: /Shock size/ }));
    const value = shock.getByLabelText("Value");
    await user.clear(value);
    await user.type(value, "10");
    expect(await shock.findByRole("alert")).toHaveTextContent("Low ≤ value ≤ high");
    expect(screen.getByText("Fix the highlighted parameters")).toBeInTheDocument();
    const before = runs.length;
    await new Promise((resolve) => setTimeout(resolve, 400));
    expect(runs.length).toBe(before);
  });

  it("shows recorded observations for a chosen country, apart from the model", async () => {
    const user = userEvent.setup();
    const { runs } = routes();
    renderRoutes(pages, "/scenario-lab/new/fixture_shock");
    await screen.findByText(/Hypothetical, not a forecast/);
    await user.selectOptions(screen.getByLabelText(/Countries/), "IN");
    expect(await screen.findByText("Energy: 2 events")).toBeInTheDocument();
    expect(screen.queryByText("Weather: 1 events")).not.toBeInTheDocument();
    expect(screen.getByText(/The model does not use it/)).toBeInTheDocument();
    await waitFor(() => {
      expect(runs.at(-1)).toMatchObject({ country_codes: ["IN"] });
    });
  });

  it("saves and opens the stored scenario", async () => {
    const user = userEvent.setup();
    const { saves } = routes();
    const { router } = renderRoutes(pages, "/scenario-lab/new/fixture_shock");
    await screen.findByText(/Hypothetical, not a forecast/);
    await user.type(screen.getByLabelText("Name"), "My test");
    await user.click(screen.getByRole("button", { name: "Save scenario" }));
    await waitFor(() => {
      expect(router.state.location.pathname).toBe(`/scenario-lab/${SAVED.id}`);
    });
    expect(saves[0]).toMatchObject({ name: "My test", model_key: "fixture_shock" });
    expect(await screen.findByText("Reproduced from stored inputs")).toBeInTheDocument();
  });

  it("shows a saved scenario with its inputs and a way to start from it", async () => {
    routes();
    renderRoutes(pages, `/scenario-lab/${SAVED.id}`);
    expect(
      await screen.findByRole("heading", { name: "FIXTURE saved | scenario" }),
    ).toBeInTheDocument();
    expect(screen.getByText("FIXTURE notes")).toBeInTheDocument();
    expect(screen.getByText("30% to 80%")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Start from this" })).toHaveAttribute(
      "href",
      `/scenario-lab/new/fixture_shock?from=${SAVED.id}`,
    );
    expect(screen.getByRole("button", { name: /Report \(Markdown\)/ })).toBeInTheDocument();
  });

  it("says when a saved scenario does not exist", async () => {
    routes({ "/api/v1/scenarios/missing": () => problem(404, "No saved scenario") });
    renderRoutes(pages, "/scenario-lab/missing");
    expect(await screen.findByText("No saved scenario with this id")).toBeInTheDocument();
  });
});
