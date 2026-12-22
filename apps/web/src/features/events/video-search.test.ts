import { videoSearchLinks, videoSearchQuery } from "./video-search";

/* Titles are test input shaped like the sources' titles, not real events. */

describe("video search", () => {
  it("searches for the event's title and UTC day", () => {
    expect(
      videoSearchQuery({ title: "Protest in Fixture City", occurred_at: "2026-12-18T00:00:00Z" }),
    ).toBe("Protest in Fixture City December 18, 2026");
  });

  it("drops the distance wording of earthquake titles", () => {
    expect(
      videoSearchQuery({
        title: "M 5.1 - 20 km SSW of Fixture Town, Fixtureland",
        occurred_at: "2026-12-18T23:59:00Z",
      }),
    ).toBe("earthquake M 5.1 Fixture Town, Fixtureland December 18, 2026");
  });

  it("escapes the title inside the link", () => {
    const [google, youtube] = videoSearchLinks({
      title: "Fight & flight #1",
      occurred_at: "2026-12-18T00:00:00Z",
    });
    expect(new URL(google?.url ?? "").searchParams.get("q")).toBe(
      "Fight & flight #1 December 18, 2026",
    );
    expect(new URL(youtube?.url ?? "").searchParams.get("search_query")).toBe(
      "Fight & flight #1 December 18, 2026",
    );
  });
});
