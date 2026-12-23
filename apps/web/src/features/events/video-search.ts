import type { EventDetail } from "./api";

type Searchable = Pick<EventDetail, "title" | "occurred_at" | "article">;

const day = new Intl.DateTimeFormat("en", {
  day: "numeric",
  month: "long",
  year: "numeric",
  timeZone: "UTC",
});

/**
 * What to type into a video search for an event: its title and UTC day. USGS titles
 * ("M 5.1 - 20 km SSW of Town, Country") become "earthquake M 5.1 Town, Country",
 * because news videos do not use the distance wording. A news headline is searched as it is.
 */
export function videoSearchQuery(event: Searchable): string {
  if (event.article) return event.article.headline;
  const quake = /^(M \d+(?:\.\d+)?) - (?:\d+ km [NESW]{1,3} of )?(.+)$/.exec(event.title);
  const subject = quake ? `earthquake ${quake[1] ?? ""} ${quake[2] ?? ""}` : event.title;
  const occurred = new Date(event.occurred_at);
  return Number.isNaN(occurred.getTime()) ? subject : `${subject} ${day.format(occurred)}`;
}

/** Search pages the reader can open. WorldNexus itself never requests them. */
export function videoSearchLinks(event: Searchable): { name: string; url: string }[] {
  const query = videoSearchQuery(event);
  return [
    {
      name: "Google Videos",
      url: `https://www.google.com/search?${new URLSearchParams({ tbm: "vid", q: query }).toString()}`,
    },
    {
      name: "YouTube",
      url: `https://www.youtube.com/results?${new URLSearchParams({ search_query: query }).toString()}`,
    },
  ];
}
