"""Intelligence briefing: the notable events of a window, each with its sources.

Built only from stored rows. The overview sentences restate database counts,
events are ordered by severity, then by reports grouped as the same event, then
by time, and each event's text is the summary the pipeline stored for it
(``stages/summaries.py``), so every line leads back to cited source records.
Enabled plugins may add findings about the same events (ADR-0038); they are
labelled with the plugin that made them. Nothing here calls a language model,
scores an event or predicts one.
"""

import asyncio
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import replace
from datetime import datetime
from typing import Final, cast

from sqlalchemy.ext.asyncio import AsyncSession

from worldnexus.modules.analysis.country_profile import source_attribution
from worldnexus.modules.analysis.repository import EventSummaryRepository
from worldnexus.modules.analysis.schemas import (
    Briefing,
    BriefingEvent,
    BriefingFinding,
    BriefingSummary,
)
from worldnexus.modules.analysis.stages.summaries import LANGUAGE
from worldnexus.modules.events import (
    EventDigest,
    EventFilters,
    event_digests,
    event_stats,
    notable_events,
)
from worldnexus.modules.sources import RecordSnapshot, record_snapshots
from worldnexus.plugins import (
    MAX_TOOL_EVENTS,
    BriefingToolInput,
    GuardedTool,
    SeverityName,
    ToolEvent,
)

DEFAULT_EVENTS: Final = 5
MAX_EVENTS: Final = 20
MAX_SOURCES_PER_EVENT: Final = 3
OVERVIEW_CATEGORIES: Final = 3

METHOD: Final = (
    "One event per group of reports, ordered by severity, then by the number of reports"
    " grouped as the same event, then newest first. No score is computed."
)
LIMITATIONS: Final = (
    "Covers only events stored from the enabled sources; anything they did not report is"
    " missing here.",
    "Severity comes from the source or from stated rules, and is unknown for many news"
    " reports; those rank below events with a known severity.",
    "Several reports of one event are not independent confirmation of it.",
)


def _plural(count: int, noun: str) -> str:
    return f"{count:,} {noun}" if count == 1 else f"{count:,} {noun}s"


def overview(
    events: int, countries: int, by_category: Sequence[tuple[str, int]], start: str, end: str
) -> list[str]:
    """Pure: sentences that restate the counts."""
    if events == 0:
        return [f"No stored event matches between {start} and {end}."]
    located = f", in {countries:,} countr{'y' if countries == 1 else 'ies'}" if countries else ""
    sentences = [f"{_plural(events, 'event')} between {start} and {end}{located}."]
    top = [f"{name} ({count:,})" for name, count in by_category[:OVERVIEW_CATEGORIES]]
    if top:
        sentences.append(f"Most events: {', '.join(top)}.")
    return sentences


def selection_reason(severity_level: str, report_count: int) -> str:
    """Pure: the stored facts that put an event where it is in the list."""
    severity = "Severity unknown" if severity_level == "unknown" else f"Severity {severity_level}"
    return f"{severity}, {_plural(report_count, 'report')}"


def _when(moment: datetime) -> str:
    return moment.strftime("%Y-%m-%d %H:%M UTC")


def _tool_event(
    digest: EventDigest, report_count: int, snapshots: Mapping[uuid.UUID, RecordSnapshot]
) -> ToolEvent:
    names = {snapshots[r].source_name for r in digest.source_record_ids if r in snapshots}
    return ToolEvent(
        id=digest.id,
        title=digest.title,
        category=digest.category,
        subcategory=digest.subcategory,
        severity_level=cast("SeverityName", digest.severity_level),
        occurred_at=digest.occurred_at,
        place_name=digest.place_name,
        country_codes=digest.country_codes,
        report_count=report_count,
        source_names=tuple(sorted(names)),
    )


async def tool_findings(
    tools: Sequence[GuardedTool], data: BriefingToolInput
) -> list[BriefingFinding]:
    """Every tool's findings in tool order; a failing tool adds none (its guard logs it)."""
    if not data.events:
        return []
    outcomes = await asyncio.gather(*(tool.analyze(data) for tool in tools))
    return [
        BriefingFinding(
            plugin=outcome.plugin_id,
            tool=outcome.tool,
            title=outcome.title,
            text=finding.text,
            event_ids=list(finding.event_ids),
        )
        for outcome in outcomes
        for finding in outcome.findings
    ]


async def briefing(
    session: AsyncSession,
    filters: EventFilters,
    *,
    limit: int,
    now: datetime,
    tools: Sequence[GuardedTool] = (),
) -> Briefing:
    stats = await event_stats(session, filters, as_of=now)
    window = replace(filters, start=stats.window.start, end=stats.window.end)
    shown = min(limit, MAX_EVENTS)
    # Tools look at more of the window than the list shows.
    notable = await notable_events(
        session, window, limit=max(shown, MAX_TOOL_EVENTS) if tools else shown
    )
    ids = [n.event_id for n in notable]
    digests = await event_digests(session, ids)
    summaries = await EventSummaryRepository(session).current_for_events(ids, LANGUAGE)
    snapshots = await record_snapshots(
        session, {r for d in digests.values() for r in d.source_record_ids}
    )

    def event(digest: EventDigest, report_count: int) -> BriefingEvent:
        summary = summaries.get(digest.id)
        return BriefingEvent(
            event_id=digest.id,
            title=digest.title,
            category=digest.category,
            subcategory=digest.subcategory,
            severity_level=digest.severity_level,
            occurred_at=digest.occurred_at,
            place_name=digest.place_name,
            report_count=report_count,
            reason=selection_reason(digest.severity_level, report_count),
            summary=BriefingSummary(
                text=summary.summary_text,
                producer=summary.producer.value,
                model_name=summary.model_name,
                generated_at=summary.generated_at,
            )
            if summary
            else None,
            sources=[
                source_attribution(snapshots[r]) for r in digest.source_record_ids if r in snapshots
            ][:MAX_SOURCES_PER_EVENT],
        )

    known = [n for n in notable if n.event_id in digests]
    return Briefing(
        generated_at=now,
        window_start=stats.window.start,
        window_end=stats.window.end,
        total_events=stats.events_detected,
        overview=overview(
            stats.events_detected,
            stats.countries_represented,
            [(c.name, c.count) for c in stats.by_category],
            _when(stats.window.start),
            _when(stats.window.end),
        ),
        events=[event(digests[n.event_id], n.report_count) for n in known[:shown]],
        findings=await tool_findings(
            tools,
            BriefingToolInput(
                window_start=stats.window.start,
                window_end=stats.window.end,
                events=tuple(
                    _tool_event(digests[n.event_id], n.report_count, snapshots) for n in known
                ),
            ),
        ),
        method=METHOD,
        limitations=list(LIMITATIONS),
    )


__all__ = [
    "DEFAULT_EVENTS",
    "MAX_EVENTS",
    "briefing",
    "overview",
    "selection_reason",
    "tool_findings",
]
