import { isAtSea, nearestCity } from "./places";

describe("nearestCity", () => {
  it("gives the distance and direction from the town, not from an outpost closer by", async () => {
    const city = await nearestCity(86.0119, 29.3635);
    expect(city).toMatchObject({
      name: "Longyearbyen",
      country: "Svalbard and Jan Mayen Islands",
      bearing: "N",
    });
    expect(city?.distanceKm).toBeCloseTo(888, -1);
  });

  it("works across the date line", async () => {
    // Between Suva (178.4 E) and Samoa, east of 180 degrees.
    expect((await nearestCity(-18.1, -179.9))?.name).toBe("Suva");
  });
});

describe("isAtSea", () => {
  it.each([
    ["north of Svalbard", 86.0119, 29.3635, true],
    ["mid-Pacific", 0, -140, true],
    ["Nagpur, India", 21.15, 79.09, false],
    ["just off Mumbai, too close to the coast to tell", 19.0, 72.7, false],
    ["Antarctica", -85, 10, false],
  ])("%s", async (_name, lat, lon, expected) => {
    expect(await isAtSea(lat, lon)).toBe(expected);
  });
});
