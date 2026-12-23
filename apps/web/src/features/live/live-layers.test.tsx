import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { envelope, mockApi } from "../../../tests/api-mock";
import { renderRoutes } from "../../../tests/render";
import { LiveLayerNotes, LiveLayerSwitches, useLiveLayers } from ".";
import { weatherText } from "./use-live-layers";
import { LIVE_STORAGE_KEY, parseVisibility } from "./visibility";

const credit = { text: "Fixture credit", url: "https://example.test/", license: "Test license" };

function layer(status: string, data: Record<string, unknown>) {
  return () => envelope({ status, provider: "fixture", credit, fetched_at: null, ...data });
}

const available = {
  "/api/v1/live/aurora": layer("available", {
    aurora: {
      observed_at: "2026-12-23T18:00:00Z",
      forecast_at: "2026-12-23T19:00:00Z",
      values: [0, 7],
    },
  }),
  "/api/v1/live/station": layer("available", {
    station: { points: [{ at: "2026-12-23T18:00:00Z", lat: 1, lon: 2, altitude_km: 420 }] },
  }),
  "/api/v1/live/weather": layer("available", {
    weather: {
      cities: [
        {
          name: "Fixture city",
          lat: 1,
          lon: 2,
          observed_at: "2026-12-23T18:00:00Z",
          temperature_c: -0.3,
          weather_code: 3,
          condition: "Overcast",
          is_day: true,
        },
      ],
    },
  }),
};

function Probe({ enabled = true }: { enabled?: boolean }) {
  const { globe, list } = useLiveLayers(enabled);
  return (
    <>
      <LiveLayerSwitches layers={list} />
      <ul>
        <LiveLayerNotes layers={list} />
      </ul>
      <output>{JSON.stringify(globe)}</output>
    </>
  );
}

function show(element = <Probe />) {
  renderRoutes([{ path: "/", element }], "/");
}

function drawn() {
  return JSON.parse(screen.getByRole("status").textContent) as Record<string, unknown>;
}

beforeEach(() => {
  localStorage.removeItem(LIVE_STORAGE_KEY);
});
afterEach(() => {
  vi.unstubAllGlobals();
});

describe("live layers", () => {
  it("draws what the API returns and credits each source", async () => {
    mockApi(available);
    show();
    expect(await screen.findByRole("link", { name: "NOAA" })).toHaveAttribute(
      "href",
      "https://example.test/",
    );
    expect(await screen.findByRole("link", { name: "NASA" })).toBeInTheDocument();
    expect(await screen.findByRole("link", { name: "Open-Meteo.com" })).toBeInTheDocument();
    expect(drawn()).toMatchObject({
      aurora: { values: [0, 7] },
      station: [{ lat: 1, lon: 2 }],
      weather: [{ lat: 1, lon: 2, text: "0°C, Overcast" }],
    });
  });

  it("takes a layer off the globe when it is switched off, and remembers it", async () => {
    mockApi(available);
    show();
    await screen.findByRole("link", { name: "NASA" });
    const toggle = screen.getByRole("switch", { name: "Space station" });
    expect(toggle).toBeChecked();
    await userEvent.click(toggle);
    expect(toggle).not.toBeChecked();
    expect(drawn().station).toBeNull();
    expect(screen.queryByRole("link", { name: "NASA" })).not.toBeInTheDocument();
    expect(parseVisibility(localStorage.getItem(LIVE_STORAGE_KEY))).toEqual({
      aurora: true,
      station: false,
      weather: true,
    });
  });

  it("says why a layer is missing instead of drawing anything", async () => {
    mockApi({
      "/api/v1/live/aurora": layer("disabled", { aurora: null }),
      "/api/v1/live/station": layer("waiting", { station: null }),
      "/api/v1/live/weather": layer("disabled", { weather: null }),
    });
    show();
    expect(await screen.findByText("Space station: no recent data")).toBeInTheDocument();
    expect(await screen.findByText("Source not enabled: aurora, city weather")).toBeInTheDocument();
    expect(drawn()).toEqual({ aurora: null, station: null, weather: null });
  });

  it("asks for nothing while disabled, as in a replay", async () => {
    const requested = mockApi(available);
    show(<Probe enabled={false} />);
    await waitFor(() => {
      expect(drawn()).toEqual({ aurora: null, station: null, weather: null });
    });
    expect(requested).toHaveLength(0);
  });
});

describe("parseVisibility", () => {
  it("shows everything unless a layer was switched off", () => {
    const all = { aurora: true, station: true, weather: true };
    expect(parseVisibility(null)).toEqual(all);
    expect(parseVisibility("not json")).toEqual(all);
    expect(parseVisibility("[]")).toEqual(all);
    expect(parseVisibility('{"weather":false,"aurora":"x"}')).toEqual({ ...all, weather: false });
  });
});

describe("weatherText", () => {
  it("rounds to whole degrees without a minus zero", () => {
    const city = {
      name: "",
      lat: 0,
      lon: 0,
      observed_at: "",
      weather_code: 0,
      condition: "Clear",
      is_day: true,
    };
    expect(weatherText({ ...city, temperature_c: -0.4 })).toBe("0°C, Clear");
    expect(weatherText({ ...city, temperature_c: -7.6 })).toBe("-8°C, Clear");
  });
});
