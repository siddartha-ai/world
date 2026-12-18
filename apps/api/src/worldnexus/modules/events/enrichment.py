"""Event enrichment: deterministic facts derived from a canonical event (ADR-0021).

``enrich`` is a pure function of a ``CanonicalEvent``: no database, no
network, no clock, no model. Every derived value records how it was derived
(``method``) so it can be told apart from what the source itself said. The
event's own fields are never changed: enrichment is stored next to the event
in ``events_event_enrichment`` (see ``processing.py``).

What it derives (docs/architecture/enrichment.md):

1. ISO 3166-1 alpha-2 codes for every country identifier the event carries;
2. the country of the event's place, from its place name, when the source gave none;
3. a check of the latitude and longitude;
4. the event's category and subcategory, with a keyword rule for a missing subcategory;
5. organizations, people, countries and named locations;
6. a normalized title, its tokens and the event fingerprint;
7. provider identifiers that let reports from different records be matched.
"""

import hashlib
import math
import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Final

from worldnexus.modules.events.models import (
    CountryMethod,
    EntityType,
    LocationPrecision,
    LocationStatus,
    SubcategoryMethod,
)
from worldnexus.modules.events.schemas import CanonicalEvent
from worldnexus.modules.events.taxonomy import TAXONOMY
from worldnexus.modules.geo import (
    CountryMatch,
    CountryMatchKind,
    countries_in_text,
    name_key,
    normalize_country,
    resolve_place_country,
)

# Bump when a change here would give a different result for the same event.
ENRICHMENT_VERSION: Final = "1"

MAX_TOKENS: Final = 64
MAX_NAMES: Final = 50
MAX_NAME_LENGTH: Final = 300
# Attribute holding provider cross-reference ids ("namespace:id"), e.g. USGS's
# list of every network id for one earthquake.
CROSS_REFERENCE_ATTRIBUTE: Final = "cross_reference_ids"
MAX_CROSS_REFERENCES: Final = 50

# Words that carry no meaning for matching titles. Deliberately short and English-only.
STOPWORDS: Final = frozenset(
    {"a", "an", "and", "at", "by", "for", "from", "in", "near", "of", "on", "or", "the", "to"}
)

_NON_ALNUM: Final = re.compile(r"[^0-9a-z]+")
# USGS place prefix: "10 km SSW of Ridgecrest, CA" -> "Ridgecrest, CA".
_DISTANCE_PREFIX: Final = re.compile(r"^\s*\d+(?:\.\d+)?\s*km\s+[NSEW]{1,3}\s+of\s+", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class CountryEvidence:
    alpha2: str
    method: CountryMethod
    value: str  # the identifier or text it was resolved from

    def as_dict(self) -> dict[str, str]:
        return {"alpha2": self.alpha2, "method": self.method.value, "value": self.value}


@dataclass(frozen=True, slots=True)
class LocationCheck:
    status: LocationStatus
    issues: tuple[str, ...]
    lat: float | None
    lon: float | None
    precision: LocationPrecision | None

    @property
    def usable_for_proximity(self) -> bool:
        """A point good enough to say two reports happened at the same place.

        A country-precision point (a centroid) is not: two events in the same
        country are not "near" each other because of it.
        """
        return (
            self.status is LocationStatus.VALID
            and self.precision is not None
            and self.precision is not LocationPrecision.COUNTRY
        )


@dataclass(frozen=True, slots=True)
class CategoryIdentification:
    category: str
    subcategory: str | None
    subcategory_method: SubcategoryMethod | None
    matched_terms: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Enrichment:
    """Everything ``enrich`` derived for one event."""

    version: str
    normalized_title: str
    title_tokens: tuple[str, ...]
    title_key: str  # SHA-256 of normalized_title
    fingerprint: str  # SHA-256 of the event's identifying features
    countries: tuple[CountryEvidence, ...]
    primary_country: CountryEvidence | None
    location: LocationCheck
    category: CategoryIdentification
    organizations: tuple[str, ...]
    persons: tuple[str, ...]
    named_locations: tuple[str, ...]
    identifiers: tuple[str, ...]
    occurred_at: datetime
    day_precision: bool  # occurred_at is a calendar day, not an instant
    notes: tuple[str, ...] = field(default=())

    @property
    def country_codes(self) -> tuple[str, ...]:
        return tuple(sorted({country.alpha2 for country in self.countries}))

    @property
    def actor_keys(self) -> frozenset[str]:
        return actor_keys(self.organizations, self.persons)

    def details(self) -> dict[str, Any]:
        """The rationale for each derived value, stored as JSON."""
        return {
            "version": self.version,
            "countries": [country.as_dict() for country in self.countries],
            "primary_country": self.primary_country.as_dict() if self.primary_country else None,
            "location": {
                "status": self.location.status.value,
                "issues": list(self.location.issues),
                "precision": self.location.precision.value if self.location.precision else None,
                "usable_for_proximity": self.location.usable_for_proximity,
            },
            "category": {
                "category": self.category.category,
                "subcategory": self.category.subcategory,
                "subcategory_method": (
                    self.category.subcategory_method.value
                    if self.category.subcategory_method
                    else None
                ),
                "matched_terms": list(self.category.matched_terms),
            },
            "day_precision": self.day_precision,
            "notes": list(self.notes),
        }


def actor_keys(organizations: Iterable[str], persons: Iterable[str]) -> frozenset[str]:
    """Organizations and people as comparison keys. Countries and places are left out:
    sharing a country or a city is not evidence of being the same event."""
    return frozenset(key for name in (*organizations, *persons) if (key := name_key(name)))


def enrich(event: CanonicalEvent) -> Enrichment:
    """Derive enrichment for ``event``. Deterministic: same event, same result."""
    normalized = normalize_title(event.title)
    tokens = content_tokens(
        title_tokens(normalized), event.location.place_name if event.location else None
    )
    location = check_location(event)
    countries, primary, country_notes = _countries(event, location)
    if (
        primary is not None
        and primary.method is CountryMethod.SOURCE
        and event.location is not None
        and event.location.place_name
    ):
        placed = resolve_place_country(event.location.place_name)
        if placed is not None and placed.alpha2 != primary.alpha2:
            location = LocationCheck(
                status=location.status,
                issues=(*location.issues, f"country_mismatch:{primary.alpha2}/{placed.alpha2}"),
                lat=location.lat,
                lon=location.lon,
                precision=location.precision,
            )
    category = identify_category(event)
    day_precision = is_day_precision(event)
    return Enrichment(
        version=ENRICHMENT_VERSION,
        normalized_title=normalized,
        title_tokens=tokens,
        title_key=_sha256(normalized),
        fingerprint=fingerprint(event, normalized, category, location, primary, day_precision),
        countries=countries,
        primary_country=primary,
        location=location,
        category=category,
        organizations=_organizations(event),
        persons=_bounded(
            ref.name for ref in event.entities if ref.entity_type is EntityType.PERSON
        ),
        named_locations=named_locations(event.location.place_name if event.location else None),
        identifiers=provider_identifiers(event),
        occurred_at=event.occurred_at,
        day_precision=day_precision,
        notes=country_notes,
    )


# --- titles and fingerprints -----------------------------------------------------


def normalize_title(title: str) -> str:
    """Accents removed, casefolded, punctuation replaced by single spaces."""
    decomposed = unicodedata.normalize("NFKD", title[:1_000])
    stripped = "".join(c for c in decomposed if not unicodedata.combining(c))
    return _NON_ALNUM.sub(" ", stripped.casefold()).strip()


def title_tokens(normalized_title: str) -> tuple[str, ...]:
    """Distinct meaningful words of a normalized title, sorted."""
    words = {word for word in normalized_title.split() if word not in STOPWORDS}
    return tuple(sorted(words))[:MAX_TOKENS]


def content_tokens(tokens: tuple[str, ...], place_name: str | None) -> tuple[str, ...]:
    """Title tokens minus the words of the place name, which proximity already compares.

    "Protest in Kyiv, Ukraine" and "Assault in Kyiv, Ukraine" share most words
    but describe different things; without the place they share none. When a
    title is nothing but its place, the full token set is kept.
    """
    if not place_name:
        return tokens
    place = set(title_tokens(normalize_title(place_name)))
    remaining = tuple(token for token in tokens if token not in place)
    return remaining or tokens


def fingerprint(
    event: CanonicalEvent,
    normalized_title: str,
    category: CategoryIdentification,
    location: LocationCheck,
    primary_country: CountryEvidence | None,
    day_precision: bool,
) -> str:
    """SHA-256 over what identifies a report: category, title, when and where.

    Two reports with the same fingerprint describe the same thing in the same
    words, at the same time (same UTC day, or same hour for exact times) and
    place (a ~11 km grid cell for city or finer points, ~111 km for regions,
    otherwise the country). Reports straddling a cell or hour boundary get
    different fingerprints, so the deduplication engine compares them directly
    and uses the fingerprint only as one signal.
    """
    when = (
        event.occurred_at.strftime("%Y-%m-%d")
        if day_precision
        else event.occurred_at.strftime("%Y-%m-%dT%H")
    )
    if location.usable_for_proximity and location.lat is not None and location.lon is not None:
        places = 0 if location.precision is LocationPrecision.REGION else 1
        where = f"{round(location.lat, places)},{round(location.lon, places)}"
    else:
        where = primary_country.alpha2 if primary_country else "-"
    parts = (
        f"v{ENRICHMENT_VERSION}",
        category.category,
        category.subcategory or "-",
        normalized_title,
        when,
        where,
    )
    return _sha256("|".join(parts))


def _sha256(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def is_day_precision(event: CanonicalEvent) -> bool:
    """Whether ``occurred_at`` stands for a whole UTC day rather than an instant.

    True when the source says so (``attributes.occurred_at_precision == "day"``,
    GDELT) or the event spans exactly one UTC day from midnight (daily forecasts).
    """
    if event.attributes.get("occurred_at_precision") == "day":
        return True
    start = event.occurred_at
    return (
        start.hour == start.minute == start.second == start.microsecond == 0
        and event.occurred_until is not None
        and event.occurred_until - start == timedelta(days=1)
    )


# --- location ----------------------------------------------------------------------


def check_location(event: CanonicalEvent) -> LocationCheck:
    """Validate the primary point beyond the schema's range checks.

    ``(0, 0)`` ("Null Island") is the classic default of a failed geocode and is
    marked suspect, as is any non-finite or out-of-range value (the schema
    rejects those already; checked again because rows can predate a rule).
    """
    location = event.location
    if location is None:
        return LocationCheck(LocationStatus.MISSING, ("no_location",), None, None, None)
    issues: list[str] = []
    lat, lon = location.lat, location.lon
    if not (math.isfinite(lat) and -90 <= lat <= 90):
        issues.append("lat_out_of_range")
    if not (math.isfinite(lon) and -180 <= lon <= 180):
        issues.append("lon_out_of_range")
    if lat == 0 and lon == 0:
        issues.append("null_island")
    if location.precision is LocationPrecision.COUNTRY:
        issues.append("country_precision")  # usable for display, not for proximity
    status = (
        LocationStatus.SUSPECT
        if any(issue != "country_precision" for issue in issues)
        else LocationStatus.VALID
    )
    return LocationCheck(status, tuple(issues), lat, lon, location.precision)


def named_locations(place_name: str | None) -> tuple[str, ...]:
    """The named places in a place string, most specific first; country names left out.

    "Kyiv, Kyyiv, Misto, Ukraine" -> ("Kyiv", "Kyyiv, Misto");
    "10 km SSW of Ridgecrest, CA" -> ("Ridgecrest",).
    """
    if not place_name:
        return ()
    text = _DISTANCE_PREFIX.sub("", place_name.strip()[:MAX_NAME_LENGTH])
    parts = [part.strip() for part in text.split(",") if part.strip()]
    # Drop trailing country names and two-letter codes (US states, ISO codes).
    while parts and (re.fullmatch(r"[A-Z]{2}", parts[-1]) or _is_country_name(parts[-1])):
        parts.pop()
    if not parts:
        return ()
    names = [parts[0]]
    if len(parts) > 1:
        names.append(", ".join(parts[1:]))
    return tuple(names)


def _is_country_name(value: str) -> bool:
    match = normalize_country(value)
    return match is not None and match.kind in {CountryMatchKind.NAME, CountryMatchKind.ALIAS}


# --- countries ------------------------------------------------------------------------


def _countries(
    event: CanonicalEvent, location: LocationCheck
) -> tuple[tuple[CountryEvidence, ...], CountryEvidence | None, tuple[str, ...]]:
    found: list[CountryEvidence] = []
    notes: list[str] = []

    def add(match: CountryMatch | None, method: CountryMethod, value: str) -> None:
        if match is None:
            notes.append(f"unresolved_country:{method.value}:{value[:64]}")
            return
        evidence = CountryEvidence(match.alpha2, method, value[:MAX_NAME_LENGTH])
        if evidence not in found:
            found.append(evidence)

    if event.country_code:
        add(normalize_country(event.country_code), CountryMethod.SOURCE, event.country_code)
    for ref in event.entities:
        if ref.country_code:
            add(normalize_country(ref.country_code), CountryMethod.ENTITY, ref.country_code)
    place_match: CountryMatch | None = None
    if event.location is not None and event.location.place_name:
        place_match = resolve_place_country(event.location.place_name)
        if place_match is not None:
            add(place_match, CountryMethod.PLACE_NAME, event.location.place_name)
    for key in ("actor1_country_code", "actor2_country_code"):
        code = event.attributes.get(key)
        if isinstance(code, str) and code:
            # CAMEO country codes are ISO alpha-3; regional codes (AFR, EUR) do not resolve.
            add(normalize_country(code) if len(code) == 3 else None, CountryMethod.ACTOR_CODE, code)
    for key in ("actor1_name", "actor2_name"):
        name = event.attributes.get(key)
        if isinstance(name, str) and name:
            match = normalize_country(name)
            if match is not None:
                add(match, CountryMethod.ACTOR_NAME, name)
    text = " ".join(part for part in (event.title, event.description or "") if part)
    seen_text: set[str] = set()
    for mention in countries_in_text(text[:20_000]):
        if mention.alpha2 not in seen_text:
            seen_text.add(mention.alpha2)
            add(mention, CountryMethod.TEXT, mention.matched)

    primary = next((c for c in found if c.method is CountryMethod.SOURCE), None)
    if (
        primary is None
        and place_match is not None
        and location.status is not LocationStatus.SUSPECT
    ):
        primary = next(c for c in found if c.method is CountryMethod.PLACE_NAME)
    return tuple(found[:MAX_NAMES]), primary, tuple(notes[:MAX_NAMES])


# --- categories --------------------------------------------------------------------------


def identify_category(event: CanonicalEvent) -> CategoryIdentification:
    """The source's category, and its subcategory or one found by a keyword rule.

    The rule looks only inside the event's own category: if exactly one
    subcategory's name (or slug words) appears in the title, it is reported
    as ``rule``. The event itself is not changed.
    """
    category = event.category.value
    if event.subcategory is not None:
        return CategoryIdentification(category, event.subcategory, SubcategoryMethod.SOURCE)
    title = f" {normalize_title(event.title)} "
    hits: dict[str, str] = {}
    for slug, display in TAXONOMY[event.category].subcategories.items():
        for term in {normalize_title(display), slug.replace("-", " ")}:
            if term and f" {term} " in title:
                hits[slug] = term
    if len(hits) == 1:
        slug, term = next(iter(hits.items()))
        return CategoryIdentification(category, slug, SubcategoryMethod.RULE, (term,))
    return CategoryIdentification(category, None, None, tuple(sorted(hits.values())))


# --- named things ----------------------------------------------------------------------


def _organizations(event: CanonicalEvent) -> tuple[str, ...]:
    """Organizations and groups the source names, plus GDELT actors that are not countries."""
    names = [
        ref.name
        for ref in event.entities
        if ref.entity_type in {EntityType.ORGANIZATION, EntityType.GROUP}
    ]
    for key in ("actor1_name", "actor2_name"):
        actor = event.attributes.get(key)
        if isinstance(actor, str) and actor.strip() and normalize_country(actor) is None:
            names.append(actor)
    return _bounded(names)


def _bounded(names: Iterable[str]) -> tuple[str, ...]:
    """Distinct (case-insensitively) single-line names, in first-seen order, bounded."""
    seen: set[str] = set()
    result: list[str] = []
    for raw in names:
        name = " ".join(str(raw).split())[:MAX_NAME_LENGTH]
        key = name_key(name)
        if key and key not in seen:
            seen.add(key)
            result.append(name)
    return tuple(result[:MAX_NAMES])


def provider_identifiers(event: CanonicalEvent) -> tuple[str, ...]:
    """Identifiers that name the same real-world report across records.

    Each source record key (``record:<slug>/<external_id>``) plus the provider's
    own cross-references (``attributes.cross_reference_ids``, e.g. ``usgs:ci1234``).
    Evidence URLs are deliberately not identifiers: one news article or one
    forecast URL can describe several distinct events.
    """
    ids = {f"record:{ref.source_slug}/{ref.external_id}" for ref in event.source_records}
    refs = event.attributes.get(CROSS_REFERENCE_ATTRIBUTE)
    if isinstance(refs, list):
        for ref in refs[:MAX_CROSS_REFERENCES]:
            if isinstance(ref, str) and re.fullmatch(r"[a-z0-9-]{1,32}:[A-Za-z0-9._-]{1,128}", ref):
                ids.add(ref)
    return tuple(sorted(ids))


__all__ = [
    "ENRICHMENT_VERSION",
    "CategoryIdentification",
    "CountryEvidence",
    "CountryMethod",
    "Enrichment",
    "LocationCheck",
    "LocationStatus",
    "SubcategoryMethod",
    "actor_keys",
    "check_location",
    "content_tokens",
    "enrich",
    "fingerprint",
    "identify_category",
    "is_day_precision",
    "named_locations",
    "normalize_title",
    "provider_identifiers",
    "title_tokens",
]
