import type { EventSummary } from "./api";
import { groupByArticle, moreFromArticle } from "./article-groups";

function event(id: string, url: string | null, headline: string | null): EventSummary {
  return {
    id,
    title: `Fixture ${id}`,
    source_url: url,
    article: headline ? { headline, publisher: "example.com" } : null,
  } as EventSummary;
}

describe("groupByArticle", () => {
  it("folds events from one article into the first one's row and keeps the order", () => {
    const groups = groupByArticle([
      event("a", "https://example.com/1", "One"),
      event("b", "https://example.com/2", "Two"),
      event("c", "https://example.com/1", "One"),
      event("d", "https://example.com/1", "One"),
    ]);
    expect(groups.map((g) => g.ids)).toEqual([["a", "c", "d"], ["b"]]);
    expect(groups.map(moreFromArticle)).toEqual(["+2 more events from this article", null]);
  });

  it("never folds events that have no article, even with the same address", () => {
    const feed = "https://example.com/feed";
    const groups = groupByArticle([event("a", feed, null), event("b", feed, null)]);
    expect(groups).toHaveLength(2);
  });
});
