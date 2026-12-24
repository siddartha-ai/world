import type { EventSummary } from "./api";

/** A list row: the first event of a news article and how many more came from it. */
export interface ArticleGroup {
  event: EventSummary;
  /** Ids of every event in the row, the shown one included. */
  ids: string[];
}

/**
 * Folds events coded from the same news article into one row, in the order given.
 * GDELT often codes ten events from one article, which would otherwise fill a feed
 * with the same headline. Events without an article always keep their own row.
 */
export function groupByArticle(events: readonly EventSummary[]): ArticleGroup[] {
  const groups: ArticleGroup[] = [];
  const byArticle = new Map<string, ArticleGroup>();
  for (const event of events) {
    const article = event.article && event.source_url ? event.source_url : null;
    const known = article ? byArticle.get(article) : undefined;
    if (known) {
      known.ids.push(event.id);
      continue;
    }
    const group = { event, ids: [event.id] };
    groups.push(group);
    if (article) byArticle.set(article, group);
  }
  return groups;
}

/** "+3 more events from this article", or null for a row with one event. */
export function moreFromArticle(group: ArticleGroup): string | null {
  const more = group.ids.length - 1;
  if (more === 0) return null;
  return `+${String(more)} more ${more === 1 ? "event" : "events"} from this article`;
}
