import { useQuery } from "@tanstack/react-query";
import { Badge } from "@/components/ui/badge";
import { SeverityBadge } from "@/components/severity";
import { formatDateTime } from "@/lib/format";
import { isAtSea } from "@/lib/places";
import { safeExternalUrl } from "@/lib/url";
import { eventHeadline, formatOccurred, newsArticleLink } from "./news";
import { videoSearchLinks } from "./video-search";
import type { EventDetail as EventDetailData, EventSource } from "./api";
import { CategoryBadge } from "./category-badge";
import { EarthquakeSection } from "./earthquake-section";
import { ExternalAnchor, Fact } from "./fact";
import {
  COUNTRY_METHOD_LABELS,
  formatCoordinates,
  formatNativeSeverity,
  PRECISION_LABELS,
} from "./format";

const STATUS_LABELS = { active: "Active", resolved: "Resolved", retracted: "Retracted" } as const;

/** A source's name, license and attribution, linked where the URL is safe. */
export function SourceAttribution({ source }: { source: EventSource }) {
  const terms = safeExternalUrl(source.terms_url);
  const home = safeExternalUrl(source.homepage_url);
  return (
    <div className="flex flex-col gap-0.5 type-small">
      <span className="text-foreground">
        {home ? <ExternalAnchor href={home}>{source.name}</ExternalAnchor> : source.name}
      </span>
      <span className="text-foreground-muted">{source.attribution}</span>
      <span className="text-foreground-subtle">
        License:{" "}
        {terms ? <ExternalAnchor href={terms}>{source.license}</ExternalAnchor> : source.license}
      </span>
    </div>
  );
}

/** Why an event has no country: its point is at sea, or nobody named one. */
function NoCountry({ event }: { event: EventDetailData }) {
  const point = event.location?.precision === "exact" ? event.location : null;
  const atSea = useQuery({
    queryKey: ["places", "at-sea", point?.lat, point?.lon],
    queryFn: () => (point ? isAtSea(point.lat, point.lon) : false),
    enabled: point !== null,
    staleTime: Infinity,
  });
  return (
    <span className="text-foreground-subtle">
      {atSea.data ? "None: this point is at sea" : "Not named by the source"}
    </span>
  );
}

/**
 * Videos from the source article, and searches the reader can open. The two are kept
 * apart and worded so that neither passes for confirmed footage of the event.
 */
function VideosSection({ event }: { event: EventDetailData }) {
  const videos = event.article_videos.flatMap(({ platform, url }) => {
    const href = safeExternalUrl(url);
    return href ? [{ platform, href }] : [];
  });
  return (
    <section aria-labelledby={`event-${event.id}-videos`} className="flex flex-col gap-2">
      <h3 id={`event-${event.id}-videos`} className="type-label text-foreground-subtle">
        Videos
      </h3>
      {videos.length > 0 ? (
        <>
          <ul className="flex flex-col gap-1">
            {videos.map(({ platform, href }, index) => (
              <li key={href} className="type-small">
                <ExternalAnchor href={href}>
                  {videos.length > 1
                    ? `Video ${String(index + 1)} on ${platform}`
                    : `Video on ${platform}`}
                </ExternalAnchor>
              </li>
            ))}
          </ul>
          <p className="type-small text-foreground-subtle">
            Embedded in the news article this event came from, as listed by GDELT. A video may be
            about something else.
          </p>
        </>
      ) : null}
      <p className="flex flex-wrap items-center gap-x-3 gap-y-1 type-small text-foreground-muted">
        <span>Search for news videos:</span>
        {videoSearchLinks(event).map(({ name, url }) => (
          <ExternalAnchor key={name} href={url}>
            {name}
          </ExternalAnchor>
        ))}
      </p>
      <p className="type-small text-foreground-subtle">
        Search results are not checked by WorldNexus and may not show this event.
      </p>
    </section>
  );
}

/**
 * Everything stored about one event. Text from sources is rendered as text
 * (React escapes it); links are only rendered for http(s) URLs.
 */
export function EventDetailView({ event }: { event: EventDetailData }) {
  const native = formatNativeSeverity(event.severity);
  const rated = event.severity.level !== "unknown";
  // USGS's flags and estimates need its own explanations; no other source reports them.
  const quake = event.source?.slug === "usgs-earthquakes" ? event.earthquake : null;
  const primary = event.location;
  const link = newsArticleLink(event);
  return (
    <article className="flex flex-col gap-4" aria-labelledby={`event-${event.id}-title`}>
      <header className="flex flex-col gap-2">
        <div className="flex flex-wrap items-center gap-1.5">
          <CategoryBadge slug={event.category.slug} name={event.category.name} />
          {event.subcategory ? <Badge tone="outline">{event.subcategory.name}</Badge> : null}
          {rated ? <SeverityBadge level={event.severity.level} /> : null}
          {event.status !== "active" ? (
            <Badge tone="neutral">{STATUS_LABELS[event.status]}</Badge>
          ) : null}
        </div>
        <h2 id={`event-${event.id}-title`} className="type-heading break-words text-foreground">
          {eventHeadline(event)}
        </h2>
        {link ? (
          <p className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
            <span className="text-foreground-muted">{link.publisher}</span>
            <ExternalAnchor href={link.href}>Read the full article</ExternalAnchor>
          </p>
        ) : null}
        {event.article ? (
          <p className="type-small text-foreground-subtle">
            Filed automatically as “{event.title}” by {event.source?.name ?? "the source"}. That can
            be wrong, so go by the headline.
          </p>
        ) : null}
      </header>

      <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 text-sm">
        <Fact label="Occurred">
          <time dateTime={event.occurred_at}>{formatOccurred(event)}</time>
          {event.occurred_until ? (
            <>
              {" – "}
              <time dateTime={event.occurred_until}>{formatDateTime(event.occurred_until)}</time>
            </>
          ) : null}
        </Fact>
        {native && !quake ? <Fact label="Measured">{native}</Fact> : null}
        {rated ? null : (
          <Fact label="Severity">
            <span className="text-foreground-subtle">Not rated by the source</span>
          </Fact>
        )}
        {primary ? (
          <Fact label="Location">
            {primary.place_name ? <span className="block">{primary.place_name}</span> : null}
            <span className="type-data text-foreground-muted">
              {formatCoordinates(primary.lat, primary.lon)}
            </span>{" "}
            <span className="text-foreground-subtle">({PRECISION_LABELS[primary.precision]})</span>
          </Fact>
        ) : (
          <Fact label="Location">
            <span className="text-foreground-subtle">Not given by the source</span>
          </Fact>
        )}
        <Fact label="Country">
          {event.country ? (
            <>
              {event.country.name ?? event.country.code}{" "}
              <span className="text-foreground-subtle">
                ({COUNTRY_METHOD_LABELS[event.country.method]})
              </span>
            </>
          ) : (
            <NoCountry event={event} />
          )}
        </Fact>
        {event.original_language ? (
          <Fact label="Reported in">
            {event.original_language.language_name ?? event.original_language.language}{" "}
            <span className="text-foreground-subtle">
              {event.original_language.translated_by
                ? `(machine-translated by ${event.original_language.translated_by} before coding;` +
                  " the source link opens the original report)"
                : "(the source link opens the original report)"}
            </span>
          </Fact>
        ) : null}
        <Fact label="Last updated">
          <time dateTime={event.last_updated_at}>{formatDateTime(event.last_updated_at)}</time>
        </Fact>
        <Fact label="First seen">
          <time dateTime={event.first_seen_at}>{formatDateTime(event.first_seen_at)}</time>
        </Fact>
      </dl>

      {event.description ? (
        <section aria-label="Description">
          <p className="type-body break-words whitespace-pre-line text-foreground-muted">
            {event.description}
          </p>
        </section>
      ) : null}

      {quake ? <EarthquakeSection event={event} quake={quake} /> : null}

      <VideosSection event={event} />

      <section aria-labelledby={`event-${event.id}-sources`} className="flex flex-col gap-2">
        <h3 id={`event-${event.id}-sources`} className="type-label text-foreground-subtle">
          Source records ({event.source_records.length})
        </h3>
        {event.source_records.length === 0 ? (
          <p className="type-small text-foreground-muted">No source record is linked.</p>
        ) : (
          <ul className="flex flex-col divide-y divide-border-subtle rounded-md border border-border-subtle">
            {event.source_records.map((record) => {
              const url = safeExternalUrl(record.source_url);
              return (
                <li
                  key={`${record.source.slug}:${record.external_id}`}
                  className="flex flex-col gap-1.5 p-2.5"
                >
                  <div className="flex flex-wrap items-center gap-1.5">
                    <Badge tone={record.role === "origin" ? "accent" : "neutral"} size="sm">
                      {record.role === "origin"
                        ? "Origin"
                        : record.role === "update"
                          ? "Update"
                          : "Corroborating"}
                    </Badge>
                    <span className="type-data break-all text-foreground-subtle">
                      {record.external_id}
                    </span>
                  </div>
                  <SourceAttribution source={record.source} />
                  <div className="flex flex-wrap gap-x-3 gap-y-0.5 type-small text-foreground-subtle">
                    {record.published_at ? (
                      <span>Published {formatDateTime(record.published_at)}</span>
                    ) : null}
                    <span>Fetched {formatDateTime(record.fetched_at)}</span>
                  </div>
                  {url ? (
                    <span className="type-small">
                      <ExternalAnchor href={url}>View at the source</ExternalAnchor>
                    </span>
                  ) : null}
                </li>
              );
            })}
          </ul>
        )}
      </section>

      {event.evidence.length > 0 ? (
        <section aria-labelledby={`event-${event.id}-evidence`} className="flex flex-col gap-2">
          <h3 id={`event-${event.id}-evidence`} className="type-label text-foreground-subtle">
            Evidence
          </h3>
          <ul className="flex flex-col gap-1">
            {event.evidence.map((item) => {
              const url = safeExternalUrl(item.uri);
              const label = item.title ?? item.publisher ?? item.uri;
              return (
                <li key={item.uri} className="type-small">
                  {url ? <ExternalAnchor href={url}>{label}</ExternalAnchor> : label}
                </li>
              );
            })}
          </ul>
        </section>
      ) : null}
    </article>
  );
}
