"""Stage 6, relationship identification: how the record's events relate to other events.

Deterministic rules, each with a rationale and a score (``LINK_RULES_VERSION``):

1. ``same_incident``: the deduplication engine grouped the two reports.
2. ``possibly_same_incident``: it found them possibly the same but did not group them.
3. ``shared_actor``: both name the same organization or person (as the source
   supplied it) within 72 hours, and are not in the same report group.
4. ``co_located``: both have a point usable for proximity within 50 km and
   occurred within 48 hours, in different report groups (e.g. an earthquake
   and a landslide).

A shared country alone is never a relationship (as in ADR-0021), and no rule
claims causation: a link says the two are worth reading together, nothing more.
"""

import math
from collections.abc import Iterable
from datetime import timedelta
from decimal import Decimal
from typing import ClassVar, Final

from worldnexus.modules.analysis.models import LinkType
from worldnexus.modules.analysis.repository import LinkRepository
from worldnexus.modules.analysis.stages.base import (
    StageContext,
    StageOutput,
    StageResult,
    StageSkipped,
)
from worldnexus.modules.analysis.stages.deduplication import DeduplicationOutput
from worldnexus.modules.events import EventDigest, events_sharing_actors, nearby_events

LINK_RULES_VERSION: Final = "l1"
ACTOR_WINDOW: Final = timedelta(hours=72)
PLACE_WINDOW: Final = timedelta(hours=48)
PLACE_RADIUS_KM: Final = 50.0
MAX_LINKS_PER_EVENT: Final = 25
_EARTH_RADIUS_KM: Final = 6371.0088


class LinkOut(StageOutput):
    from_event_id: str
    to_event_id: str
    link_type: LinkType
    rule: str
    score: Decimal
    rationale: str
    evidence: dict[str, object]


class RelationshipsOutput(StageOutput):
    rule_version: str
    links: list[LinkOut]


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * _EARTH_RADIUS_KM * math.asin(min(1.0, math.sqrt(a)))


def _score(value: float) -> Decimal:
    return Decimal(max(0.0, min(1.0, value))).quantize(Decimal("0.0001"))


def links_from_duplicates(dedup: DeduplicationOutput) -> list[LinkOut]:
    """Pure: rules 1 and 2 from the deduplication stage's output."""
    links: list[LinkOut] = []
    for event in dedup.events:
        for peer in event.peers:
            if peer.same_cluster:
                link_type, rule = LinkType.SAME_INCIDENT, "grouped_duplicate"
            elif peer.outcome == "possible_duplicate":
                link_type, rule = LinkType.POSSIBLY_SAME_INCIDENT, "possible_duplicate"
            else:
                continue
            links.append(
                LinkOut(
                    from_event_id=event.event_id,
                    to_event_id=peer.event_id,
                    link_type=link_type,
                    rule=rule,
                    score=peer.score if peer.score else _score(1.0 if peer.same_cluster else 0.5),
                    rationale=f"deduplication: {peer.outcome} ({peer.rule}): {peer.rationale}"[
                        :1000
                    ],
                    evidence={"dedup_outcome": peer.outcome, "dedup_rule": peer.rule},
                )
            )
    return links


def link_shared_actor(subject: EventDigest, other: EventDigest) -> LinkOut | None:
    """Pure: rule 3."""
    if subject.cluster_id is not None and subject.cluster_id == other.cluster_id:
        return None
    mine = {n.casefold(): n for n in (*subject.organizations, *subject.persons)}
    shared = sorted(mine[n.casefold()] for n in (*other.organizations, *other.persons)
                    if n.casefold() in mine)  # fmt: skip
    if not shared:
        return None
    hours = abs((subject.occurred_at - other.occurred_at).total_seconds()) / 3600
    if hours > ACTOR_WINDOW.total_seconds() / 3600:
        return None
    score = 0.5 + 0.1 * min(len(shared), 3) + 0.2 * (1 - hours / 72)
    return LinkOut(
        from_event_id=str(subject.id),
        to_event_id=str(other.id),
        link_type=LinkType.SHARED_ACTOR,
        rule="shared_actor",
        score=_score(score),
        rationale=f"both name {', '.join(shared[:5])}; {hours:.1f} h apart",
        evidence={"shared_actors": shared[:10], "hours_apart": round(hours, 2)},
    )


def link_co_located(subject: EventDigest, other: EventDigest) -> LinkOut | None:
    """Pure: rule 4."""
    if subject.cluster_id is not None and subject.cluster_id == other.cluster_id:
        return None
    if not (subject.usable_for_proximity and other.usable_for_proximity):
        return None
    if None in (subject.lat, subject.lon, other.lat, other.lon):
        return None
    assert subject.lat is not None and subject.lon is not None  # noqa: S101 - narrowed above
    assert other.lat is not None and other.lon is not None  # noqa: S101
    km = haversine_km(subject.lat, subject.lon, other.lat, other.lon)
    hours = abs((subject.occurred_at - other.occurred_at).total_seconds()) / 3600
    if km > PLACE_RADIUS_KM or hours > PLACE_WINDOW.total_seconds() / 3600:
        return None
    score = 0.5 * (1 - km / PLACE_RADIUS_KM) + 0.5 * (1 - hours / 48)
    return LinkOut(
        from_event_id=str(subject.id),
        to_event_id=str(other.id),
        link_type=LinkType.CO_LOCATED,
        rule="co_located",
        score=_score(score),
        rationale=(
            f"{km:.1f} km and {hours:.1f} h apart ({subject.category} and {other.category});"
            " proximity only, not a cause"
        ),
        evidence={"distance_km": round(km, 2), "hours_apart": round(hours, 2)},
    )


def _unique(links: Iterable[LinkOut]) -> list[LinkOut]:
    seen: set[tuple[str, str, str]] = set()
    result: list[LinkOut] = []
    for link in links:
        key = (link.from_event_id, link.to_event_id, link.link_type.value)
        if key not in seen and link.from_event_id != link.to_event_id:
            seen.add(key)
            result.append(link)
    return result


class RelationshipStage:
    name: ClassVar[str] = "relationships"
    version: ClassVar[str] = LINK_RULES_VERSION
    output_model: ClassVar[type[StageOutput]] = RelationshipsOutput

    async def run(self, context: StageContext) -> StageResult:
        if not context.events:
            return StageResult(
                "skipped", StageSkipped(reason="the record produced no event"), "no event"
            )
        dedup = context.output("deduplication", DeduplicationOutput)
        links = links_from_duplicates(dedup) if dedup else []
        for event in context.events:
            if event.status == "retracted":
                continue
            found: list[LinkOut] = []
            actors = [*event.organizations, *event.persons]
            for other in await events_sharing_actors(
                context.session, event, actors, window=ACTOR_WINDOW
            ):
                link = link_shared_actor(event, other)
                if link:
                    found.append(link)
            for other in await nearby_events(
                context.session, event, radius_km=PLACE_RADIUS_KM, window=PLACE_WINDOW
            ):
                link = link_co_located(event, other)
                if link:
                    found.append(link)
            found.sort(key=lambda link: (-link.score, link.to_event_id))
            links.extend(found[:MAX_LINKS_PER_EVENT])
        links = _unique(links)
        await LinkRepository(context.session).add_links(
            [
                {
                    "from_event_id": link.from_event_id,
                    "to_event_id": link.to_event_id,
                    "link_type": link.link_type,
                    "rule": link.rule,
                    "rule_version": LINK_RULES_VERSION,
                    "score": link.score,
                    "rationale": link.rationale,
                    "evidence": link.evidence,
                    "job_id": context.job_id,
                }
                for link in links
            ]
        )
        counts: dict[str, int] = {}
        for link in links:
            counts[link.link_type.value] = counts.get(link.link_type.value, 0) + 1
        summary = ", ".join(f"{n} {t}" for t, n in sorted(counts.items())) or "no related events"
        return StageResult(
            "succeeded", RelationshipsOutput(rule_version=LINK_RULES_VERSION, links=links), summary
        )


__all__ = [
    "LINK_RULES_VERSION",
    "LinkOut",
    "RelationshipStage",
    "RelationshipsOutput",
    "haversine_km",
    "link_co_located",
    "link_shared_actor",
    "links_from_duplicates",
]
