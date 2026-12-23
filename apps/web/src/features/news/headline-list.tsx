import { ExternalLink } from "lucide-react";
import { formatDateTime, formatInteger, formatRelative } from "@/lib/format";
import { safeExternalUrl } from "@/lib/url";
import type { NewsTopic, Story } from "./api";

const MAX_COUNTRIES = 4;

interface HeadlineListProps {
  stories: readonly Story[];
  /** The topic the list is for: each headline says which of its words matched it. */
  topic: NewsTopic;
}

/**
 * Headlines as their outlets wrote them, each linking to the outlet's own page.
 * Nothing here is checked by WorldNexus, so the row says who published it, when,
 * and why it is on this list.
 */
export function HeadlineList({ stories, topic }: HeadlineListProps) {
  return (
    <ul aria-label="Headlines" className="divide-y divide-border-subtle">
      {stories.map((story) => (
        <HeadlineRow key={story.id} story={story} topic={topic} />
      ))}
    </ul>
  );
}

function HeadlineRow({ story, topic }: { story: Story; topic: NewsTopic }) {
  const href = safeExternalUrl(story.url);
  const match = story.topics.find((t) => t.topic === topic);
  const at = story.published_at ?? story.seen_at;
  const countries = story.countries.slice(0, MAX_COUNTRIES).map((c) => c.name ?? c.code);
  const more = story.countries.length - countries.length;
  return (
    <li className="flex flex-col gap-0.5 px-3 py-2">
      {href ? (
        <a
          href={href}
          target="_blank"
          rel="noopener noreferrer"
          className="group type-body break-words text-foreground hover:text-accent focus-visible:focus-ring"
        >
          {story.title}
          <ExternalLink
            aria-hidden="true"
            className="ml-1 inline size-3 align-baseline text-foreground-subtle group-hover:text-accent"
          />
          <span className="sr-only"> (opens {story.outlet})</span>
        </a>
      ) : (
        <span className="type-body break-words text-foreground">{story.title}</span>
      )}
      <span className="flex flex-wrap items-center gap-x-2 gap-y-0.5 type-small text-foreground-subtle">
        <span className="text-foreground-muted">{story.outlet}</span>
        <time dateTime={at} title={formatDateTime(at)}>
          {story.published_at ? "" : "read "}
          {formatRelative(at)}
        </time>
        {story.article_count > 1 ? (
          <span>{formatInteger(story.article_count)} articles</span>
        ) : null}
        {countries.length > 0 ? (
          <span>
            Mentions {countries.join(", ")}
            {more > 0 ? ` and ${formatInteger(more)} more` : ""}
          </span>
        ) : null}
        {match ? <span title={`GDELT theme ${match.theme}`}>Listed for “{match.word}”</span> : null}
      </span>
    </li>
  );
}
