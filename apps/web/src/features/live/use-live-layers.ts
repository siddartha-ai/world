import { useMemo } from "react";
import type { GlobeLive } from "@/features/globe";
import type { Schemas } from "@/lib/api";
import { formatShortDateTime } from "@/lib/format";
import { useLocalStore } from "@/lib/local-store";
import { useAurora, useCityWeather, useStation } from "./api";
import { visibilityStore, type LiveLayerId } from "./visibility";

export interface LiveLayer {
  id: LiveLayerId;
  name: string;
  on: boolean;
  /** "off" when switched off; otherwise whether it is on the globe, or why not. */
  state: "off" | "loading" | "shown" | "waiting" | "disabled" | "error";
  /** What is shown and when it is for, followed by the source's name. */
  detail: string;
  sourceName: string;
  credit: Schemas["LayerCredit"] | null;
}

interface LayerQuery {
  data?: { status: Schemas["LayerStatus"]; credit: Schemas["LayerCredit"] };
  isError: boolean;
}

function stateOf({ data, isError }: LayerQuery): LiveLayer["state"] {
  if (!data) return isError ? "error" : "loading";
  return data.status === "available" ? "shown" : data.status;
}

/** "12°C, Rain" */
export function weatherText(city: Schemas["CityWeather"]): string {
  // Adding 0 turns -0 into 0.
  return `${String(Math.round(city.temperature_c) + 0)}°C, ${city.condition}`;
}

/** The live layers: what to draw on the globe and what to say about each. */
export function useLiveLayers(enabled: boolean): { globe: GlobeLive; list: LiveLayer[] } {
  const on = useLocalStore(visibilityStore);
  const aurora = useAurora(enabled && on.aurora);
  const station = useStation(enabled && on.station);
  const weather = useCityWeather(enabled && on.weather);

  const auroraData = aurora.data?.aurora ?? null;
  const points = station.data?.station?.points ?? null;
  const cities = weather.data?.weather?.cities ?? null;
  const globe = useMemo<GlobeLive>(
    () => ({
      aurora: enabled && on.aurora ? auroraData : null,
      station: enabled && on.station ? points : null,
      weather:
        enabled && on.weather
          ? (cities?.map((city) => ({
              lat: city.lat,
              lon: city.lon,
              text: weatherText(city),
            })) ?? null)
          : null,
    }),
    [enabled, on, auroraData, points, cities],
  );

  const layer = (
    id: LiveLayerId,
    name: string,
    query: LayerQuery,
    detail: string,
    sourceName: string,
  ): LiveLayer => ({
    id,
    name,
    on: on[id],
    state: on[id] ? stateOf(query) : "off",
    detail,
    sourceName,
    credit: query.data?.credit ?? null,
  });
  const firstCity = cities?.[0];
  return {
    globe,
    list: [
      layer(
        "aurora",
        "Aurora",
        aurora,
        auroraData ? `Aurora forecast for ${formatShortDateTime(auroraData.forecast_at)}:` : "",
        "NOAA",
      ),
      layer("station", "Space station", station, "Space station path (dashed: ahead):", "NASA"),
      layer(
        "weather",
        "City weather",
        weather,
        firstCity ? `Weather at ${formatShortDateTime(firstCity.observed_at)}:` : "",
        "Open-Meteo.com",
      ),
    ],
  };
}
