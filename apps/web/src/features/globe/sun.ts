const DEG = Math.PI / 180;
const DAY_MS = 86_400_000;
/** 2000-01-01T12:00:00Z, the J2000.0 epoch the formulas below count from. */
const J2000_MS = Date.UTC(2000, 0, 1, 12);

/**
 * Where on Earth the sun is directly overhead at `time` (epoch milliseconds).
 * The half of the globe facing this point is in daylight. Uses the
 * low-precision solar coordinates of the Astronomical Almanac, good to a few
 * hundredths of a degree for 1950 to 2050: far finer than the drawn twilight.
 */
export function subsolarPoint(time: number): { lat: number; lon: number } {
  const days = (time - J2000_MS) / DAY_MS;
  const anomaly = (357.529 + 0.98560028 * days) * DEG;
  const meanLongitude = 280.459 + 0.98564736 * days;
  const longitude =
    (meanLongitude + 1.915 * Math.sin(anomaly) + 0.02 * Math.sin(2 * anomaly)) * DEG;
  const obliquity = (23.439 - 0.00000036 * days) * DEG;
  const rightAscension =
    Math.atan2(Math.cos(obliquity) * Math.sin(longitude), Math.cos(longitude)) / DEG;
  const siderealAngle = (18.697374558 + 24.06570982441908 * days) * 15;
  const lon = rightAscension - siderealAngle;
  return {
    lat: Math.asin(Math.sin(obliquity) * Math.sin(longitude)) / DEG,
    lon: ((((lon + 180) % 360) + 360) % 360) - 180,
  };
}
