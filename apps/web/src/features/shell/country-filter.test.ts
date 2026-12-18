import type { Country } from "./api";
import { filterCountries } from "./country-filter";

const COUNTRIES: Country[] = [
  { code: "AX", alpha3: "ALA", name: "Åland Islands" },
  { code: "IN", alpha3: "IND", name: "India" },
  { code: "ID", alpha3: "IDN", name: "Indonesia" },
  { code: "GB", alpha3: "GBR", name: "United Kingdom" },
];

describe("filterCountries", () => {
  it("returns every country for an empty query", () => {
    expect(filterCountries(COUNTRIES, "  ")).toHaveLength(4);
  });

  it("puts exact code matches first, then prefixes, then substrings", () => {
    expect(filterCountries(COUNTRIES, "ind").map((c) => c.code)).toEqual(["IN", "ID"]);
    expect(filterCountries(COUNTRIES, "gb").map((c) => c.code)).toEqual(["GB"]);
    expect(filterCountries(COUNTRIES, "kingdom").map((c) => c.code)).toEqual(["GB"]);
  });

  it("ignores accents", () => {
    expect(filterCountries(COUNTRIES, "aland").map((c) => c.code)).toEqual(["AX"]);
  });
});
