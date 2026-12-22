import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { envelope, mockApi, problem } from "../../../tests/api-mock";
import { renderRoutes } from "../../../tests/render";
import { CountryRiskCard } from "./country-risk-card";
import { explainActivity } from "./labels";
import { RiskOverviewCard } from "./risk-overview-card";

/* Responses are test input shaped like the API's risk schemas, not real indicators. */

const country = { code: "JP", alpha3: "JPN", name: "Japan" };
const window = { start: "2026-11-22T00:00:00Z", end: "2026-12-22T00:00:00Z", days: 30 };
const limitations = ["Indicators describe stored events only. They are not forecasts."];

const above = {
  state: "above_usual" as const,
  observed: 9,
  usual: { expected: 2.1, lower: 0, upper: 5, distribution: "poisson" as const, windows_used: 8 },
  ratio: 4.29,
  coverage: 1,
  baseline: [2, 1, 3, 2, 2, 1, 3, 2],
};

function countryRisk(windowDays: number) {
  return {
    country,
    method_version: "risk-v1",
    generated_at: "2026-12-22T00:10:00Z",
    window: { ...window, days: windowDays },
    baseline_start: "2026-03-01T00:00:00Z",
    categories: [
      {
        category: "natural-disaster",
        sources: ["fixture-source"],
        activity: above,
        severity: {
          state: "stated",
          rated: 9,
          severe_or_extreme: 3,
          unrated: 0,
          share: 1 / 3,
          lower: 0.15,
          upper: 0.59,
        },
        concentration: { country_events: 25, world_events: 100, share: 0.25 },
      },
      {
        category: "geopolitics",
        sources: ["fixture-news"],
        activity: {
          state: "insufficient_history",
          observed: 3,
          usual: null,
          ratio: null,
          coverage: null,
          baseline: [1, 0],
        },
        severity: {
          state: "too_few_rated",
          rated: 0,
          severe_or_extreme: 0,
          unrated: 3,
          share: null,
          lower: null,
          upper: null,
        },
        concentration: { country_events: 4, world_events: 40, share: 0.1 },
      },
    ],
    dependencies: {
      status: "unavailable",
      reason: "No connected source provides dependency data.",
    },
    limitations,
  };
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("CountryRiskCard", () => {
  it("shows each indicator with its inputs and uncertainty, and no score", async () => {
    const user = userEvent.setup();
    const requested = mockApi({
      "/api/v1/risk/countries/JP": (url) =>
        envelope(countryRisk(Number(url.searchParams.get("window_days")))),
    });
    renderRoutes([{ path: "/", element: <CountryRiskCard code="JP" /> }]);
    const list = await screen.findByRole("list", { name: "Indicators by category" });
    const [disaster, politics] = within(list).getAllByRole("listitem");
    expect(within(disaster as HTMLElement).getByText("Above usual range")).toBeInTheDocument();
    expect(within(disaster as HTMLElement).getByText("4.3× expected")).toBeInTheDocument();
    expect(
      within(disaster as HTMLElement).getByText(/usual range from the previous 8 periods is 0–5/),
    ).toBeInTheDocument();
    expect(
      within(disaster as HTMLElement).getByText(/33% of 9 rated \(90% interval 15%–59%\)/),
    ).toBeInTheDocument();
    expect(within(disaster as HTMLElement).getByText(/25.0% \(25 of 100\)/)).toBeInTheDocument();
    expect(within(politics as HTMLElement).getByText("Not enough history")).toBeInTheDocument();
    expect(within(politics as HTMLElement).getByText(/too few rated events/)).toBeInTheDocument();
    expect(screen.getByText(/Dependencies: No connected source/)).toBeInTheDocument();
    expect(screen.queryByText(/score/i)).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "7 days" }));
    expect(screen.getByRole("button", { name: "7 days" })).toHaveAttribute("aria-pressed", "true");
    expect(requested.some((u) => u.searchParams.get("window_days") === "7")).toBe(true);
  });

  it("says so when it cannot load", async () => {
    mockApi({ "/api/v1/risk/countries/JP": () => problem(503, "unavailable") });
    renderRoutes([{ path: "/", element: <CountryRiskCard code="JP" /> }]);
    expect(await screen.findByText("Risk indicators could not be loaded")).toBeInTheDocument();
  });
});

describe("RiskOverviewCard", () => {
  it("lists pairs above their usual range with links", async () => {
    mockApi({
      "/api/v1/risk/overview": () =>
        envelope({
          method_version: "risk-v1",
          generated_at: "2026-12-22T00:10:00Z",
          window,
          states: { above_usual: 1, within_usual: 4, insufficient_history: 7 },
          above_usual: [{ country, category: "natural-disaster", activity: above }],
          limitations,
        }),
    });
    renderRoutes([{ path: "/", element: <RiskOverviewCard linkTo={(c) => `/countries/${c}`} /> }]);
    const link = await screen.findByRole("link", { name: /Japan/ });
    expect(link).toHaveAttribute("href", "/countries/JP");
    expect(screen.getByText("1 of 5 compared pairs", { exact: false })).toBeInTheDocument();
  });

  it("explains an empty result", async () => {
    mockApi({
      "/api/v1/risk/overview": () =>
        envelope({
          method_version: "risk-v1",
          generated_at: "2026-12-22T00:10:00Z",
          window,
          states: { incomplete_coverage: 3 },
          above_usual: [],
          limitations,
        }),
    });
    renderRoutes([{ path: "/", element: <RiskOverviewCard linkTo={(c) => c} /> }]);
    expect(await screen.findByText("Nothing above its usual range")).toBeInTheDocument();
    expect(screen.getByText(/enough covered history/)).toBeInTheDocument();
  });
});

describe("explainActivity", () => {
  it("states why there is no comparison", () => {
    expect(
      explainActivity(
        {
          state: "incomplete_coverage",
          observed: 2,
          usual: null,
          ratio: null,
          coverage: 0.25,
          baseline: [],
        },
        7,
      ),
    ).toBe(
      "2 events in the last 7 days, but the sources were polled for only 25% of it, so it is not compared.",
    );
  });
});
