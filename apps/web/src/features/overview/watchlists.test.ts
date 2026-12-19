import { addWatchlist, parseWatchlists, removeWatchlist, watchlistSearch } from "./watchlists";

const NOW = new Date("2026-12-19T08:00:00Z");

describe("watchlists", () => {
  it("keeps only the filter params of a view", () => {
    const params = new URLSearchParams(
      "cat=weather&cat=finance&range=7d&event=x&view=list&from=a&to=b&country=IN",
    );
    expect(watchlistSearch(params)).toBe("cat=weather&cat=finance&range=7d&country=IN");
  });

  it("adds newest first, trims names and replaces one with the same name", () => {
    let lists = addWatchlist([], "  Quakes  ", "cat=earthquake", NOW, "1");
    lists = addWatchlist(lists, "Storms", "cat=weather", NOW, "2");
    lists = addWatchlist(lists, "Quakes", "cat=earthquake&range=7d", NOW, "3");
    expect(lists.map((l) => [l.id, l.name, l.search])).toEqual([
      ["3", "Quakes", "cat=earthquake&range=7d"],
      ["2", "Storms", "cat=weather"],
    ]);
    expect(addWatchlist(lists, "   ", "", NOW, "4")).toHaveLength(2);
    expect(removeWatchlist(lists, "3").map((l) => l.id)).toEqual(["2"]);
  });

  it("ignores malformed storage", () => {
    expect(parseWatchlists("not json")).toEqual([]);
    expect(parseWatchlists('{"a":1}')).toEqual([]);
    expect(
      parseWatchlists(
        JSON.stringify([{ id: "1", name: "A", search: "", createdAt: "x" }, { id: 2 }]),
      ),
    ).toHaveLength(1);
  });
});
