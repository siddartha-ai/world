import { ArrowLeft, Eye } from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router";
import { SeverityBadge } from "@/components/severity";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ErrorState, LoadingState } from "@/components/ui/states";
import {
  categoryName,
  SECTION_STATUS,
  useCountryProfile,
  windowLabel,
  type ProfileSection,
} from "@/features/countries";
import { useWatchlists } from "@/features/overview";
import { CountryRiskCard } from "@/features/risk";
import { ApiError } from "@/lib/api";
import { formatInteger, formatRelative } from "@/lib/format";
import { isSeverityLevel } from "@/lib/severity";
import { useDocumentTitle } from "@/lib/use-document-title";
import { Chip, ChipRow, MobilePage } from "./ui";

const WINDOWS = [7, 30, 90, 365] as const;
const EVENTS_PER_SECTION = 5;

/** One country's intelligence profile, condensed for a phone. */
export function MobileCountryPage() {
  const { code = "" } = useParams();
  const upper = code.toUpperCase();
  const [days, setDays] = useState<(typeof WINDOWS)[number]>(30);
  const profile = useCountryProfile(upper, days);
  const { lists, save } = useWatchlists();
  const name = profile.data?.country.name ?? upper;
  useDocumentTitle(name);
  const watchSearch = new URLSearchParams({ country: upper, range: "7d" }).toString();
  const watching = lists.some((l) => l.search === watchSearch);

  return (
    <MobilePage>
      <Link
        to="/m/countries"
        className="flex min-h-11 items-center gap-1.5 self-start rounded-md px-2 text-sm font-medium text-foreground-muted hover:text-foreground focus-visible:focus-ring"
      >
        <ArrowLeft aria-hidden="true" className="size-4" />
        Countries
      </Link>
      <div className="flex items-start justify-between gap-2 px-1">
        <h1 className="type-title text-foreground">{name}</h1>
        <Button
          variant={watching ? "secondary" : "primary"}
          className="min-h-11"
          disabled={watching}
          onClick={() => {
            save(`${name}: last 7 days`, watchSearch);
          }}
        >
          <Eye aria-hidden="true" />
          {watching ? "Watching" : "Watch"}
        </Button>
      </div>
      <ChipRow label="Period">
        {WINDOWS.map((w) => (
          <Chip
            key={w}
            pressed={days === w}
            onClick={() => {
              setDays(w);
            }}
          >
            {windowLabel(w)}
          </Chip>
        ))}
      </ChipRow>

      {profile.isPending ? (
        <LoadingState label="Loading profile…" />
      ) : profile.isError ? (
        <ErrorState
          title={
            profile.error instanceof ApiError && profile.error.status === 404
              ? "Unknown country code"
              : "The profile could not be loaded"
          }
          description={profile.error.message}
        />
      ) : (
        <>
          <section aria-label="Overview" className="grid grid-cols-2 gap-2">
            <Stat label="Events" value={formatInteger(profile.data.overview.total_events)} />
            <Stat
              label="Last update"
              value={
                profile.data.overview.last_updated_at
                  ? formatRelative(profile.data.overview.last_updated_at)
                  : "None"
              }
            />
          </section>
          {profile.data.overview.by_category.length > 0 ? (
            <section aria-labelledby="by-category" className="flex flex-col gap-2">
              <h2 id="by-category" className="type-heading text-foreground">
                By category
              </h2>
              <CategoryBars rows={profile.data.overview.by_category} />
            </section>
          ) : null}
          <CountryRiskCard code={upper} />
          <section aria-labelledby="sections" className="flex flex-col gap-2">
            <h2 id="sections" className="type-heading text-foreground">
              Topics
            </h2>
            {profile.data.sections.map((s) => (
              <SectionItem key={s.key} section={s} />
            ))}
          </section>
          <Link
            to={`/countries/${upper}`}
            className="flex min-h-11 items-center justify-center rounded-md border border-border text-sm font-medium text-foreground hover:bg-surface-3 focus-visible:focus-ring"
          >
            Timeline, relations and sources (desktop view)
          </Link>
        </>
      )}
    </MobilePage>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex flex-col rounded-lg border border-border-subtle bg-surface-1 p-3">
      <span className="text-xs text-foreground-muted">{label}</span>
      <span className="text-lg font-semibold text-foreground tabular-nums">{value}</span>
    </div>
  );
}

function CategoryBars({ rows }: { rows: { category: string; events: number }[] }) {
  const max = Math.max(1, ...rows.map((r) => r.events));
  return (
    <ul className="flex flex-col gap-1.5">
      {rows.map((r) => (
        <li key={r.category} className="flex flex-col gap-0.5">
          <span className="flex justify-between text-sm">
            <span className="text-foreground">{categoryName(r.category)}</span>
            <span className="text-foreground-muted tabular-nums">{formatInteger(r.events)}</span>
          </span>
          <span aria-hidden="true" className="h-1.5 overflow-hidden rounded-full bg-surface-3">
            <span
              className="block h-full rounded-full bg-accent"
              style={{ width: `${String((r.events / max) * 100)}%` }}
            />
          </span>
        </li>
      ))}
    </ul>
  );
}

function SectionItem({ section }: { section: ProfileSection }) {
  const status = SECTION_STATUS[section.status] ?? {
    label: section.status,
    tone: "outline" as const,
  };
  const hasEvents = section.events.length > 0;
  return (
    <details className="group rounded-lg border border-border-subtle bg-surface-1">
      <summary className="flex min-h-14 cursor-pointer list-none items-center gap-2 px-3 py-2 focus-visible:focus-ring">
        <span className="flex min-w-0 flex-1 flex-col">
          <span className="font-medium text-foreground">{section.title}</span>
          <span className="text-xs text-foreground-muted">
            {section.event_count > 0
              ? `${formatInteger(section.event_count)} ${section.event_count === 1 ? "event" : "events"}`
              : status.label}
          </span>
        </span>
        <Badge tone={status.tone}>
          {section.status === "available" ? "Open" : status.label.split(":")[0]}
        </Badge>
      </summary>
      <div className="flex flex-col gap-2 border-t border-border-subtle p-3">
        {section.note ? <p className="type-small text-foreground-muted">{section.note}</p> : null}
        {hasEvents ? (
          <ul className="flex flex-col gap-2">
            {section.events.slice(0, EVENTS_PER_SECTION).map((e) => (
              <li key={e.event_id}>
                <Link
                  to={`/m/events/${e.event_id}`}
                  className="flex w-full flex-col gap-1 rounded-md bg-surface-2 p-2.5 text-left focus-visible:focus-ring"
                >
                  <span className="flex items-center gap-2 text-xs text-foreground-muted">
                    <time dateTime={e.occurred_at}>{formatRelative(e.occurred_at)}</time>
                    {isSeverityLevel(e.severity_level) ? (
                      <SeverityBadge level={e.severity_level} className="ml-auto" />
                    ) : null}
                  </span>
                  <span className="line-clamp-2 text-sm font-medium break-words text-foreground">
                    {e.title}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        ) : (
          <p className="type-small text-foreground-muted">{status.label}.</p>
        )}
      </div>
    </details>
  );
}
