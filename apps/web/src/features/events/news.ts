import { formatDateTime, formatUtcDay } from "@/lib/format";
import { safeExternalUrl } from "@/lib/url";
import type { EventSummary } from "./api";

type NewsFields = Pick<EventSummary, "title" | "article" | "source" | "source_url">;

/** What to call an event: the news headline when its source gives one, else its title. */
export function eventHeadline(event: Pick<EventSummary, "title" | "article">): string {
  return event.article?.headline ?? event.title;
}

/** Sources whose records point at somebody else's news article (ADR-0027). */
const NEWS_SOURCE_TYPES: readonly string[] = ["aggregator", "news"];

/** The article an event was coded from: a safe link and the site it is on. */
export function newsArticleLink(event: NewsFields): { href: string; publisher: string } | null {
  if (!event.article && !NEWS_SOURCE_TYPES.includes(event.source?.source_type ?? "")) return null;
  const href = safeExternalUrl(event.source_url);
  if (!href) return null;
  return {
    href,
    publisher: event.article?.publisher ?? new URL(href).hostname.replace(/^www\./, ""),
  };
}

/** When an event occurred; only the day when that is all its source gives. */
export function formatOccurred(
  event: Pick<EventSummary, "occurred_at" | "occurred_on_day_only">,
): string {
  return event.occurred_on_day_only
    ? formatUtcDay(event.occurred_at)
    : formatDateTime(event.occurred_at);
}
