import { eventHeadline, formatOccurred, newsArticleLink } from "./news";

/* Test input shaped like the API, not real events. */

const source = {
  slug: "fixture-news",
  name: "Fixture news",
  license: "Test licence",
  attribution: "Fixture attribution",
  homepage_url: null,
  terms_url: null,
  source_type: "aggregator",
};
const event = {
  title: "Fight in Fixture City",
  article: { headline: "Fixture headline", publisher: "news.example" },
  source,
  source_url: "https://www.example.org/story",
};

describe("eventHeadline", () => {
  it("prefers the article's headline and falls back to the title", () => {
    expect(eventHeadline(event)).toBe("Fixture headline");
    expect(eventHeadline({ ...event, article: null })).toBe("Fight in Fixture City");
  });
});

describe("newsArticleLink", () => {
  it("names the publisher, or the site when the source lists none", () => {
    expect(newsArticleLink(event)?.publisher).toBe("news.example");
    expect(newsArticleLink({ ...event, article: null })).toEqual({
      href: "https://www.example.org/story",
      publisher: "example.org",
    });
  });

  it("gives nothing for measurements and unsafe links", () => {
    const measured = { ...event, article: null, source: { ...source, source_type: "primary" } };
    expect(newsArticleLink(measured)).toBeNull();
    expect(newsArticleLink({ ...event, source_url: "javascript:alert(1)" })).toBeNull();
  });
});

describe("formatOccurred", () => {
  it("shows no time when the source gives only the day", () => {
    const occurred_at = "2026-12-23T00:00:00Z";
    expect(formatOccurred({ occurred_at, occurred_on_day_only: true })).toBe("Dec 23, 2026");
    expect(formatOccurred({ occurred_at, occurred_on_day_only: false })).toMatch(/:\d\d/);
  });
});
