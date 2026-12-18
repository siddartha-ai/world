"""Storing and reading canonical events.

``record_canonical_event`` turns a validated ``CanonicalEvent`` into rows:
the event, its primary location, entity links, source links and evidence.
It never touches the provider's original payload, which the sources module
stores in ``sources_source_record``; the event only points at those records.

References are resolved, never guessed. If a category, country or source
record named by the event is not in the database, nothing is written and
``UnresolvedReferencesError`` lists every missing reference, so the caller
can quarantine the record with the reasons.

The caller owns the transaction (repositories flush, never commit).
"""

import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from worldnexus.modules.events.models import (
    Entity,
    Event,
    EventEntity,
    EventEvidence,
    EventLocation,
    EventStatus,
    LocationRole,
)
from worldnexus.modules.events.repository import (
    CategoryRepository,
    EntityRepository,
    EventRepository,
)
from worldnexus.modules.events.schemas import (
    CanonicalEvent,
    Confidence,
    EntityRef,
    EvidenceRef,
    Location,
    RecordKey,
    Severity,
    SourceRecordRef,
)
from worldnexus.modules.geo import alpha2_by_country_ids, country_ids_by_alpha2
from worldnexus.modules.sources import record_keys_for_ids, resolve_valid_record_ids


@dataclass(frozen=True, slots=True)
class UnresolvedReference:
    kind: str  # "category" | "subcategory" | "country" | "source_record"
    value: str
    reason: str


class UnresolvedReferencesError(LookupError):
    """The event names things that are not in the database; nothing was written."""

    def __init__(self, missing: Iterable[UnresolvedReference]) -> None:
        self.missing = tuple(missing)
        summary = ", ".join(f"{m.kind} {m.value!r} ({m.reason})" for m in self.missing)
        super().__init__(f"unresolved references: {summary}")


@dataclass(frozen=True, slots=True)
class _Resolved:
    category_id: uuid.UUID
    subcategory_id: uuid.UUID | None
    countries: dict[str, uuid.UUID]
    records: dict[tuple[str, str], uuid.UUID]


async def record_canonical_event(session: AsyncSession, canonical: CanonicalEvent) -> Event:
    """Insert a new event from its canonical form and return the stored row."""
    if canonical.id is not None:
        msg = "record_canonical_event creates events; the canonical event already has an id"
        raise ValueError(msg)
    resolved = await _resolve(session, canonical)
    events = EventRepository(session)

    event = await events.add(_event_row(canonical, resolved))
    if canonical.location is not None:
        await _add_location(events, event, canonical.location, canonical, resolved)
    for ref in canonical.source_records:
        await events.link_source_record(
            event, source_record_id=resolved.records[ref.key], role=ref.role
        )
    for entity_ref in canonical.entities:
        await _link_entity(session, event, entity_ref, resolved)
    for evidence_ref in canonical.evidence:
        await events.add_evidence(_evidence_row(event, evidence_ref, resolved))
    return event


@dataclass(frozen=True, slots=True)
class OriginEvent:
    """The event a source record created, as the ingestion pipeline needs to see it."""

    id: uuid.UUID
    status: EventStatus
    first_seen_at: datetime


async def find_event_by_origin(
    session: AsyncSession, source_record_id: uuid.UUID
) -> OriginEvent | None:
    """The event created from ``source_record_id``, if one exists."""
    event = await EventRepository(session).find_by_origin_record(source_record_id)
    if event is None:
        return None
    return OriginEvent(id=event.id, status=event.status, first_seen_at=event.first_seen_at)


async def update_canonical_event(
    session: AsyncSession, event_id: uuid.UUID, canonical: CanonicalEvent
) -> Event:
    """Rewrite a stored event from a newer canonical form of the same item.

    ``first_seen_at`` keeps the stored value (when WorldNexus first saw the
    event never changes). Locations, entities and evidence are replaced; source
    links are only ever added, so corroborating records are not lost. Raises
    ``UnresolvedReferencesError`` and writes nothing if a reference is missing.
    """
    events = EventRepository(session)
    event = await events.get(event_id)
    if event is None:
        msg = f"event {event_id} does not exist"
        raise LookupError(msg)
    merged = _keep_first_seen(canonical, event.first_seen_at)
    resolved = await _resolve(session, merged)
    _apply_columns(event, merged, resolved)
    await events.clear_details(event.id)
    if merged.location is not None:
        await _add_location(events, event, merged.location, merged, resolved)
    linked = await events.linked_source_record_ids(event.id)
    for ref in merged.source_records:
        record_id = resolved.records[ref.key]
        if record_id not in linked:
            await events.link_source_record(event, source_record_id=record_id, role=ref.role)
    for entity_ref in merged.entities:
        await _link_entity(session, event, entity_ref, resolved)
    for evidence_ref in merged.evidence:
        await events.add_evidence(_evidence_row(event, evidence_ref, resolved))
    await session.flush()
    return event


async def retract_event(session: AsyncSession, event_id: uuid.UUID, *, at: datetime) -> None:
    """Mark an event ``retracted``: its source withdrew it. The row is kept for audit."""
    event = await EventRepository(session).get(event_id)
    if event is None:
        msg = f"event {event_id} does not exist"
        raise LookupError(msg)
    event.status = EventStatus.RETRACTED
    event.last_updated_at = max(at, event.first_seen_at)
    await session.flush()


def _keep_first_seen(canonical: CanonicalEvent, first_seen_at: datetime) -> CanonicalEvent:
    data = canonical.model_dump(exclude={"id", "missing_optional_fields"})
    data["first_seen_at"] = first_seen_at
    data["last_updated_at"] = max(first_seen_at, canonical.last_updated_at)
    return CanonicalEvent.model_validate(data)


async def load_canonical_event(session: AsyncSession, event_id: uuid.UUID) -> CanonicalEvent | None:
    """Read a stored event back in canonical form, or None if it does not exist."""
    event = await EventRepository(session).get_with_details(event_id)
    if event is None:
        return None
    primary = next((loc for loc in event.locations if loc.is_primary), None)
    lat_lon = await EventRepository(session).location_lat_lon(primary.id) if primary else None
    record_ids = [link.source_record_id for link in event.sources]
    record_ids += [e.source_record_id for e in event.evidence if e.source_record_id]
    record_ids += [link.source_record_id for link in event.entity_links if link.source_record_id]
    record_keys = await record_keys_for_ids(session, record_ids)
    country_ids = [event.country_id] + [link.entity.country_id for link in event.entity_links]
    countries = await alpha2_by_country_ids(session, [c for c in country_ids if c is not None])

    def key(record_id: uuid.UUID | None) -> RecordKey | None:
        if record_id is None or record_id not in record_keys:
            return None
        slug, external_id = record_keys[record_id]
        return RecordKey(source_slug=slug, external_id=external_id)

    return CanonicalEvent.model_validate(
        {
            "id": event.id,
            "title": event.title,
            "description": event.description,
            "category": event.category.slug,
            "subcategory": event.subcategory.slug if event.subcategory else None,
            "severity": Severity(
                level=event.severity_level,
                score=event.severity_normalized,
                native_value=event.severity_native,
                native_unit=event.severity_unit,
            ),
            "status": event.status,
            "occurred_at": event.occurred_at,
            "occurred_until": event.occurred_until,
            "first_seen_at": event.first_seen_at,
            "last_updated_at": event.last_updated_at,
            "location": _location_from_row(primary, lat_lon) if primary and lat_lon else None,
            "country_code": countries.get(event.country_id) if event.country_id else None,
            "entities": [
                EntityRef(
                    name=link.entity.name,
                    entity_type=link.entity.entity_type,
                    role=link.role,
                    wikidata_id=link.entity.wikidata_id,
                    country_code=countries.get(link.entity.country_id)
                    if link.entity.country_id
                    else None,
                    confidence=link.confidence,
                    mentioned_in=key(link.source_record_id),
                )
                for link in sorted(event.entity_links, key=lambda link: link.id)
            ],
            "source_records": [
                SourceRecordRef(
                    source_slug=record_keys[link.source_record_id][0],
                    external_id=record_keys[link.source_record_id][1],
                    role=link.role,
                )
                for link in sorted(event.sources, key=lambda link: link.id)
            ],
            "evidence": [
                EvidenceRef(
                    kind=item.kind,
                    uri=item.uri,
                    title=item.title,
                    publisher=item.publisher,
                    retrieved_at=item.retrieved_at,
                    content_hash=item.content_hash,
                    from_record=key(item.source_record_id),
                )
                for item in sorted(event.evidence, key=lambda item: item.id)
            ],
            "confidence": _confidence_from_row(event),
            "attributes": event.attributes,
        },
        # Stored rows were validated on the way in; the clock check must not
        # reject them later because "now" moved.
        context={"now": event.last_updated_at},
    )


# --- resolution ------------------------------------------------------------------


async def _resolve(session: AsyncSession, canonical: CanonicalEvent) -> _Resolved:
    missing: list[UnresolvedReference] = []

    slugs = [canonical.category.value]
    if canonical.subcategory is not None:
        slugs.append(canonical.subcategory)
    categories = await CategoryRepository(session).get_by_slugs(slugs)
    category = categories.get(canonical.category.value)
    if category is None:
        missing.append(UnresolvedReference("category", canonical.category.value, "not seeded"))
    elif category.parent_id is not None:
        missing.append(
            UnresolvedReference("category", category.slug, "is not a top-level category")
        )
    subcategory = categories.get(canonical.subcategory) if canonical.subcategory else None
    if canonical.subcategory is not None and subcategory is None:
        missing.append(UnresolvedReference("subcategory", canonical.subcategory, "not seeded"))

    codes = {canonical.country_code} | {e.country_code for e in canonical.entities}
    wanted_codes = {code for code in codes if code is not None}
    countries = await country_ids_by_alpha2(session, wanted_codes)
    missing += [
        UnresolvedReference("country", code, "not in geo_country")
        for code in sorted(wanted_codes - countries.keys())
    ]

    keys = [ref.key for ref in canonical.source_records]
    records = await resolve_valid_record_ids(session, keys)
    missing += [
        UnresolvedReference("source_record", f"{slug}/{external_id}", "unknown or quarantined")
        for slug, external_id in keys
        if (slug, external_id) not in records
    ]

    if missing or category is None:
        raise UnresolvedReferencesError(missing)
    return _Resolved(
        category_id=category.id,
        subcategory_id=subcategory.id if subcategory else None,
        countries=countries,
        records=records,
    )


# --- canonical -> rows ---------------------------------------------------------------


def _event_row(canonical: CanonicalEvent, resolved: _Resolved) -> Event:
    event = Event()
    _apply_columns(event, canonical, resolved)
    # Seen when first seen; the ingestion pipeline moves it on (ADR-0021).
    event.last_seen_at = canonical.first_seen_at
    return event


def _apply_columns(event: Event, canonical: CanonicalEvent, resolved: _Resolved) -> None:
    confidence = canonical.confidence
    event.category_id = resolved.category_id
    event.subcategory_id = resolved.subcategory_id
    event.title = canonical.title
    event.description = canonical.description
    event.status = canonical.status
    event.occurred_at = canonical.occurred_at
    event.occurred_until = canonical.occurred_until
    event.first_seen_at = canonical.first_seen_at
    event.last_updated_at = canonical.last_updated_at
    event.severity_level = canonical.severity.level
    event.severity_normalized = canonical.severity.score
    event.severity_native = canonical.severity.native_value
    event.severity_unit = canonical.severity.native_unit
    event.confidence_score = confidence.score if confidence else None
    event.confidence_level = confidence.level if confidence else None
    event.confidence_method = confidence.method if confidence else None
    event.confidence_rationale = confidence.rationale if confidence else None
    event.confidence_model_name = confidence.model_name if confidence else None
    event.confidence_assessed_at = confidence.assessed_at if confidence else None
    event.country_id = (
        resolved.countries.get(canonical.country_code) if canonical.country_code else None
    )
    event.attributes = dict(canonical.attributes)


async def _add_location(
    events: EventRepository,
    event: Event,
    location: Location,
    canonical: CanonicalEvent,
    resolved: _Resolved,
) -> None:
    await events.add_location(
        event,
        lat=location.lat,
        lon=location.lon,
        precision=location.precision,
        role=LocationRole.PRIMARY,
        is_primary=True,
        elevation_m=location.elevation_m,
        place_name=location.place_name,
        country_id=resolved.countries.get(canonical.country_code)
        if canonical.country_code
        else None,
    )


async def _link_entity(
    session: AsyncSession, event: Event, ref: EntityRef, resolved: _Resolved
) -> None:
    entities = EntityRepository(session)
    entity = (
        await entities.get_by_wikidata_id(ref.wikidata_id)
        if ref.wikidata_id
        else await entities.find_by_type_and_name(ref.entity_type, ref.name)
    )
    if entity is None:
        entity = await entities.add(
            Entity(
                entity_type=ref.entity_type,
                name=ref.name,
                wikidata_id=ref.wikidata_id,
                country_id=resolved.countries.get(ref.country_code) if ref.country_code else None,
            )
        )
    await entities.link_to_event(
        EventEntity(
            event_id=event.id,
            entity_id=entity.id,
            role=ref.role,
            confidence=ref.confidence,
            source_record_id=resolved.records[ref.mentioned_in.key] if ref.mentioned_in else None,
        )
    )


def _evidence_row(event: Event, ref: EvidenceRef, resolved: _Resolved) -> EventEvidence:
    return EventEvidence(
        event_id=event.id,
        kind=ref.kind,
        uri=ref.uri,
        title=ref.title,
        publisher=ref.publisher,
        retrieved_at=ref.retrieved_at,
        content_hash=ref.content_hash,
        source_record_id=resolved.records[ref.from_record.key] if ref.from_record else None,
    )


# --- rows -> canonical ---------------------------------------------------------------


def _location_from_row(location: EventLocation, lat_lon: tuple[float, float]) -> Location:
    lat, lon = lat_lon
    return Location(
        lat=lat,
        lon=lon,
        precision=location.precision,
        place_name=location.place_name,
        elevation_m=location.elevation_m,
    )


def _confidence_from_row(event: Event) -> Confidence | None:
    if (
        event.confidence_score is None
        or event.confidence_level is None
        or event.confidence_method is None
        or event.confidence_assessed_at is None
    ):
        return None
    return Confidence(
        score=event.confidence_score,
        level=event.confidence_level,
        method=event.confidence_method,
        assessed_at=event.confidence_assessed_at,
        rationale=event.confidence_rationale,
        model_name=event.confidence_model_name,
    )
