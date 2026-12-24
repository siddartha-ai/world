import { useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { formatInteger } from "@/lib/format";
import { nearestCity } from "@/lib/places";
import type { EventDetail } from "./api";
import {
  depthZone,
  formatIntensity,
  isDefaultDepth,
  magnitudeTypeMeaning,
  pagerMeaning,
  type EarthquakeDetails,
} from "./earthquake";
import { ExternalAnchor, Fact } from "./fact";

function Note({ children }: { children: ReactNode }) {
  return <span className="block type-small text-foreground-subtle">{children}</span>;
}

function NearestCityFact({ lat, lon }: { lat: number; lon: number }) {
  const city = useQuery({
    queryKey: ["places", "nearest-city", lat, lon],
    queryFn: () => nearestCity(lat, lon),
    staleTime: Infinity,
  });
  if (!city.data) return null;
  const { name, country, distanceKm, bearing } = city.data;
  return (
    <Fact label="Nearest city">
      {distanceKm < 10
        ? `Less than 10 km from ${name}, ${country}`
        : `${formatInteger(distanceKm)} km ${bearing} of ${name}, ${country}`}
      <Note>Measured by WorldNexus to the cities on its globe. A smaller town may be closer.</Note>
    </Fact>
  );
}

function Magnitude({ quake }: { quake: EarthquakeDetails }) {
  if (quake.magnitude === null) return null;
  const meaning = magnitudeTypeMeaning(quake.magnitude_type);
  return (
    <Fact label="Magnitude">
      {quake.magnitude.toFixed(1)}
      {quake.magnitude_type ? (
        <Note>
          Type {quake.magnitude_type}
          {meaning ? `: ${meaning}` : null}
        </Note>
      ) : null}
    </Fact>
  );
}

function Depth({ km }: { km: number }) {
  return (
    <Fact label="Depth">
      {km.toFixed(km % 1 === 0 ? 0 : 1)} km ({depthZone(km)})
      {isDefaultDepth(km) ? (
        <Note>
          USGS often enters {km} km when the data can’t pin down the depth, so this may not be
          exact.
        </Note>
      ) : null}
    </Fact>
  );
}

/** What USGS measured and estimated, in plain words, and why a value is missing. */
export function EarthquakeSection({
  event,
  quake,
}: {
  event: EventDetail;
  quake: EarthquakeDetails;
}) {
  const id = `event-${event.id}-earthquake`;
  const reports = quake.felt_reports ?? 0;
  const pager = pagerMeaning(quake.pager_alert);
  return (
    <section aria-labelledby={id} className="flex flex-col gap-2">
      <h3 id={id} className="type-label text-foreground-subtle">
        About this earthquake
      </h3>
      <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2 text-sm">
        <Magnitude quake={quake} />
        {quake.depth_km !== null ? <Depth km={quake.depth_km} /> : null}
        {event.location?.precision === "exact" ? (
          <NearestCityFact lat={event.location.lat} lon={event.location.lon} />
        ) : null}
        <Fact label="Felt by people">
          {reports > 0
            ? `${formatInteger(reports)} ${reports === 1 ? "report" : "reports"} sent to USGS`
            : "No reports sent to USGS"}
          {reports > 0 && quake.cdi != null ? (
            <Note>Strongest shaking reported: {formatIntensity(quake.cdi)}</Note>
          ) : null}
        </Fact>
        <Fact label="Shaking">
          {quake.mmi !== null ? (
            <>
              {formatIntensity(quake.mmi)}
              <Note>The strongest USGS estimates anywhere, from instruments and models.</Note>
            </>
          ) : (
            <span className="text-foreground-subtle">No USGS estimate</span>
          )}
        </Fact>
        <Fact label="Likely harm">
          {pager ?? (
            <>
              <span className="text-foreground-subtle">No USGS estimate</span>
              <Note>
                USGS estimates casualties and damage for magnitude 5.5 and up, and for some smaller
                earthquakes in the US.
              </Note>
            </>
          )}
        </Fact>
        {quake.tsunami_flag !== null ? (
          <Fact label="Tsunami">
            {quake.tsunami_flag
              ? "Flagged by USGS as a large ocean earthquake"
              : "Not flagged by USGS"}
            <Note>
              The flag doesn’t say whether there is a tsunami. Official warnings:{" "}
              <ExternalAnchor href="https://www.tsunami.gov/">tsunami.gov</ExternalAnchor>
            </Note>
          </Fact>
        ) : null}
        {quake.review_status === "reviewed" ? (
          <Fact label="Checked">Reviewed by a person</Fact>
        ) : quake.review_status === "automatic" ? (
          <Fact label="Checked">Not yet: computed automatically, and may change</Fact>
        ) : null}
      </dl>
    </section>
  );
}
