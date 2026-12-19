"""Event correlation rules (ADR-0028): meaningful relationships across categories.

Pure functions, no I/O. Each :class:`Rule` names a driver side and an exposed
side by category and subcategory (a natural hazard and the infrastructure near
it, a supply disruption and a market report on the same commodity, a
vulnerability and the software ecosystem it touches, a trade restriction and
the industry it names), the time window in which the exposed event must
follow the driver, and the geography it needs. :func:`evaluate` checks one
ordered pair and returns a :class:`Correlation` with a label, a confidence,
the evidence behind it and an explanation, or ``None``.

Labels, strongest first:

- ``directly_documented``: a report on the exposed event attributes it to the
  driver in so many words ("closed due to the flooding"); the passage is
  quoted as evidence. The rule's time and place conditions still apply, so a
  report about another earthquake is not mistaken for this one.
- ``strongly_supported``: time, place and category fit, and an independent
  signal corroborates it (a shared company, location, commodity or country,
  or the exposed report names the hazard).
- ``potential_association``: time, place and category fit, nothing more.
- ``hypothesis``: a weak signal (country-level overlap only, or a shared
  industry); something to check, not a finding.

Never asserted: causation. Temporal coincidence alone never produces a
correlation; every rule needs place, a shared entity or a shared term as
well, and a report that denies the link ("not caused by the earthquake")
removes it. Explanations say "association" unless a source documents it.
"""

import math
import re
import uuid
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Final

from worldnexus.modules.analysis.models import CorrelationLabel, RelationType
from worldnexus.modules.events import EventDigest

CORRELATION_VERSION: Final = "r1"
MAX_TEXT_CHARS: Final = 20_000
EXCERPT_CHARS: Final = 300
_EARTH_RADIUS_KM: Final = 6371.0088


# Confidence band per label (floor, ceiling) and how long a result stands before it is
# re-evaluated. Weaker labels expire sooner.
LABEL_BANDS: Final[Mapping[CorrelationLabel, tuple[float, float]]] = {
    CorrelationLabel.DIRECTLY_DOCUMENTED: (0.85, 0.95),
    CorrelationLabel.STRONGLY_SUPPORTED: (0.65, 0.8),
    CorrelationLabel.POTENTIAL_ASSOCIATION: (0.45, 0.6),
    CorrelationLabel.HYPOTHESIS: (0.2, 0.35),
}
LABEL_TTL: Final[Mapping[CorrelationLabel, timedelta]] = {
    CorrelationLabel.DIRECTLY_DOCUMENTED: timedelta(days=30),
    CorrelationLabel.STRONGLY_SUPPORTED: timedelta(days=14),
    CorrelationLabel.POTENTIAL_ASSOCIATION: timedelta(days=7),
    CorrelationLabel.HYPOTHESIS: timedelta(days=3),
}

# category -> allowed subcategories (None: any subcategory, including unknown).
type CategorySpec = Mapping[str, frozenset[str] | None]


@dataclass(frozen=True, slots=True)
class Entity:
    entity_type: str
    name: str  # as found (or as normalized by the extractor)

    @property
    def key(self) -> tuple[str, str]:
        return (self.entity_type, self.name.casefold())


@dataclass(frozen=True, slots=True)
class Subject:
    """One event with what correlation reads: its digest, the current text of its
    reports (by source record) and the entities extracted from them."""

    digest: EventDigest
    texts: tuple[tuple[uuid.UUID, str], ...] = ()
    entities: frozenset[Entity] = frozenset()

    @property
    def text(self) -> str:
        parts = [self.digest.title, self.digest.description or ""]
        parts.extend(text for _, text in self.texts)
        return "\n".join(p for p in parts if p)[:MAX_TEXT_CHARS]

    def names(self, *types: str) -> dict[str, str]:
        """casefolded name -> display name, for entities of ``types`` (organizations and
        companies also include the names the source supplied)."""
        found = {e.name.casefold(): e.name for e in self.entities if e.entity_type in types}
        if {"organization", "company"} & set(types):
            found.update({n.casefold(): n for n in self.digest.organizations})
        return found

    def countries(self) -> set[str]:
        codes = {c.upper() for c in self.digest.country_codes}
        if self.digest.primary_country_code:
            codes.add(self.digest.primary_country_code.upper())
        return codes


@dataclass(frozen=True, slots=True)
class Rule:
    relation_type: RelationType
    drivers: CategorySpec
    exposed: CategorySpec
    before: timedelta  # how far the exposed event may precede the driver (reporting lag)
    after: timedelta  # how long after the driver (or its end) the exposed event may occur
    geography: str  # "proximity": point radius or shared country; "none": not needed
    description: str

    def matches_driver(self, digest: EventDigest) -> bool:
        return _matches(self.drivers, digest)

    def matches_exposed(self, digest: EventDigest) -> bool:
        return _matches(self.exposed, digest)


def _matches(spec: CategorySpec, digest: EventDigest) -> bool:
    if digest.category not in spec:
        return False
    allowed = spec[digest.category]
    return allowed is None or digest.subcategory in allowed


WIDE_HAZARDS: Final = frozenset(
    {
        "tropical-cyclone",
        "winter-storm",
        "tsunami",
        "drought",
        "extreme-heat",
        "extreme-cold",
        "heavy-precipitation",
        "flood",
    }
)
HAZARD_RADIUS_KM: Final = 150.0
WIDE_HAZARD_RADIUS_KM: Final = 400.0

RULES: Final[tuple[Rule, ...]] = (
    Rule(
        RelationType.INFRASTRUCTURE_DISRUPTION,
        drivers={"natural-disaster": None, "weather": None},
        exposed={
            "infrastructure": None,
            "energy": frozenset(
                {
                    "power-outage",
                    "fuel-supply-disruption",
                    "energy-facility-incident",
                    "nuclear-incident",
                }
            ),
            "aviation": frozenset({"airport-disruption", "airspace-restriction"}),
            "maritime": frozenset({"port-disruption", "shipping-route-disruption"}),
            "technology": frozenset({"service-outage"}),
        },
        before=timedelta(hours=6),
        after=timedelta(days=7),
        geography="proximity",
        description="natural hazard and infrastructure disruption nearby",
    ),
    Rule(
        RelationType.COMMODITY_EXPOSURE,
        drivers={
            "energy": frozenset(
                {"fuel-supply-disruption", "energy-facility-incident", "nuclear-incident"}
            ),
            "maritime": frozenset({"shipping-route-disruption", "port-disruption", "piracy"}),
        },
        exposed={"finance": frozenset({"market-movement", "economic-indicator"})},
        before=timedelta(hours=6),
        after=timedelta(days=7),
        geography="none",
        description="energy or shipping disruption and a market report on the same commodity",
    ),
    Rule(
        RelationType.SOFTWARE_ECOSYSTEM_EXPOSURE,
        drivers={"cybersecurity": frozenset({"vulnerability", "malware", "ransomware"})},
        exposed={
            "technology": frozenset({"service-outage"}),
            "cybersecurity": frozenset({"data-breach", "ransomware", "malware"}),
        },
        before=timedelta(days=1),
        after=timedelta(days=30),
        geography="none",
        description="cyber threat and the software ecosystem or organizations it touches",
    ),
    Rule(
        RelationType.INDUSTRY_EXPOSURE,
        drivers={
            "geopolitics": frozenset({"sanctions"}),
            "technology": frozenset({"tech-regulation"}),
        },
        exposed={
            "finance": None,
            "energy": None,
            "maritime": None,
            "aviation": None,
            "technology": frozenset({"service-outage", "product-launch"}),
        },
        before=timedelta(days=1),
        after=timedelta(days=30),
        geography="none",
        description="trade restriction and an industry or company it names",
    ),
)

# Words a report uses for the driver, by driver subcategory (or category when unknown).
TRIGGERS: Final[Mapping[str, tuple[str, ...]]] = {
    "earthquake": ("earthquake", "quake", "tremor", "aftershock", "seismic"),
    "volcanic-eruption": ("eruption", "volcano", "volcanic ash", "ashfall"),
    "tsunami": ("tsunami",),
    "wildfire": ("wildfire", "wildfires", "bushfire", "forest fire", "blaze"),
    "flood": ("flood", "floods", "flooding", "floodwaters"),
    "landslide": ("landslide", "landslides", "mudslide"),
    "drought": ("drought",),
    "tropical-cyclone": ("cyclone", "hurricane", "typhoon", "tropical storm", "storm"),
    "severe-thunderstorm": ("thunderstorm", "thunderstorms", "storm", "storms", "lightning"),
    "tornado": ("tornado", "tornadoes"),
    "winter-storm": ("winter storm", "snowstorm", "blizzard", "ice storm", "storm"),
    "extreme-heat": ("heatwave", "heat wave", "extreme heat"),
    "extreme-cold": ("cold snap", "extreme cold", "deep freeze"),
    "heavy-precipitation": ("heavy rain", "rainfall", "downpour", "downpours", "rain"),
    "natural-disaster": ("disaster", "earthquake", "flood", "flooding", "wildfire"),
    "weather": ("storm", "weather", "heavy rain"),
    "fuel-supply-disruption": ("supply disruption", "supply cut", "pipeline", "refinery"),
    "energy-facility-incident": ("refinery", "pipeline", "plant", "terminal", "explosion"),
    "nuclear-incident": ("nuclear", "reactor"),
    "shipping-route-disruption": ("shipping disruption", "shipping", "strait", "canal"),
    "port-disruption": ("port", "terminal", "dock strike"),
    "piracy": ("piracy", "pirates", "hijacking"),
    "vulnerability": ("vulnerability", "flaw", "exploit", "bug"),
    "malware": ("malware",),
    "ransomware": ("ransomware", "cyberattack", "cyber attack"),
    "sanctions": ("sanctions", "embargo", "export controls", "export ban", "tariffs"),
    "tech-regulation": ("regulation", "export controls", "ban", "new rules"),
}

# Commodities a supply disruption and a market report can share (canonical -> terms).
COMMODITIES: Final[Mapping[str, tuple[str, ...]]] = {
    "crude oil": ("crude", "oil price", "oil prices", "oil futures", "brent", "wti", "petroleum"),
    "natural gas": ("natural gas", "lng", "gas price", "gas prices"),
    "refined fuels": ("gasoline", "petrol", "diesel", "jet fuel", "fuel oil"),
    "coal": ("coal",),
    "uranium": ("uranium",),
    "electricity": ("electricity price", "electricity prices", "power price", "power prices"),
    "container shipping": ("freight rate", "freight rates", "shipping rates", "container rates"),
}

_CAUSAL: Final = (
    r"caused by|due to|because of|as a result of|owing to|triggered by|blamed on|"
    r"attributed to|damaged by|knocked out by|disrupted by|in response to|citing"
)
_DENIAL: Final = (
    r"not (?:caused by|due to|related to|linked to|connected to|because of)|unrelated to|"
    r"no (?:link|connection) (?:to|with)"
)
_FILLER: Final = r"(?:(?:the|a|an|this|that|last|recent|week's|month's|[\w'-]+)\s+){0,4}?"
_CVE: Final = re.compile(r"\bCVE-\d{4}-\d{4,7}\b", re.IGNORECASE)


def _term_pattern(terms: Iterable[str]) -> str:
    return "|".join(re.escape(t) for t in sorted(set(terms), key=len, reverse=True))


def _contains(text: str, terms: Iterable[str]) -> list[str]:
    folded = text.casefold()
    return sorted(
        {t for t in terms if re.search(rf"(?<![\w-]){re.escape(t.casefold())}(?![\w-])", folded)}
    )


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * _EARTH_RADIUS_KM * math.asin(min(1.0, math.sqrt(a)))


def triggers_for(digest: EventDigest) -> tuple[str, ...]:
    return TRIGGERS.get(digest.subcategory or "", ()) or TRIGGERS.get(digest.category, ())


def hazard_radius_km(digest: EventDigest) -> float:
    return WIDE_HAZARD_RADIUS_KM if digest.subcategory in WIDE_HAZARDS else HAZARD_RADIUS_KM


def _sentence_around(text: str, start: int, end: int) -> str:
    left = max(text.rfind(".", 0, start), text.rfind("\n", 0, start)) + 1
    stops = [i for i in (text.find(".", end), text.find("\n", end)) if i != -1]
    right = min(stops) + 1 if stops else len(text)
    excerpt = " ".join(text[left:right].split())
    if len(excerpt) > EXCERPT_CHARS:
        mid = (start - left + end - left) // 2
        lo = max(0, mid - EXCERPT_CHARS // 2)
        excerpt = "…" + excerpt[lo : lo + EXCERPT_CHARS - 2] + "…"
    return excerpt


@dataclass(frozen=True, slots=True)
class Attribution:
    source_record_id: uuid.UUID | None
    excerpt: str
    denied: bool


def find_attribution(exposed: Subject, triggers: Iterable[str]) -> Attribution | None:
    """A sentence in a report on ``exposed`` that attributes it to one of ``triggers``
    ("closed due to the flooding"), or denies such a link. A denial wins."""
    terms = _term_pattern(triggers)
    if not terms:
        return None
    denial = re.compile(rf"\b(?:{_DENIAL})\s+{_FILLER}(?:{terms})(?![\w-])", re.IGNORECASE)
    causal = re.compile(rf"\b(?:{_CAUSAL})\s+{_FILLER}(?:{terms})(?![\w-])", re.IGNORECASE)
    sources: list[tuple[uuid.UUID | None, str]] = [
        (None, f"{exposed.digest.title}. {exposed.digest.description or ''}")
    ]
    sources.extend(exposed.texts)
    found: Attribution | None = None
    for record_id, text in sources:
        text = text[:MAX_TEXT_CHARS]
        if match := denial.search(text):
            return Attribution(record_id, _sentence_around(text, *match.span()), denied=True)
        if found is None and (match := causal.search(text)):
            # A negated causal phrase ("was not due to") is a denial, caught above.
            found = Attribution(record_id, _sentence_around(text, *match.span()), denied=False)
    return found


@dataclass(frozen=True, slots=True)
class Signals:
    distance_km: float | None = None
    lag_hours: float = 0.0
    proximity: str | None = None  # "point" | "country" | None
    shared_countries: tuple[str, ...] = ()
    shared_entities: tuple[str, ...] = ()  # organizations and companies
    shared_locations: tuple[str, ...] = ()
    shared_industries: tuple[str, ...] = ()
    shared_terms: tuple[str, ...] = ()  # commodities, CVE identifiers
    hazard_mentioned: tuple[str, ...] = ()
    attribution: Attribution | None = None


@dataclass(frozen=True, slots=True)
class Correlation:
    from_event_id: uuid.UUID
    to_event_id: uuid.UUID
    relation_type: RelationType
    label: CorrelationLabel
    confidence: Decimal
    explanation: str
    evidence: dict[str, object]
    supporting_record_ids: tuple[uuid.UUID, ...]
    evaluated_at: datetime
    expires_at: datetime
    signals: Signals = field(repr=False, default_factory=Signals)


def _lag_ok(rule: Rule, driver: EventDigest, exposed: EventDigest) -> float | None:
    """Hours from the driver to the exposed event, or None outside the rule's window."""
    lag = exposed.occurred_at - driver.occurred_at
    end = (driver.occurred_until or driver.occurred_at) - driver.occurred_at
    if lag < -rule.before or lag > end + rule.after:
        return None
    return lag.total_seconds() / 3600


def _proximity(
    driver: Subject, exposed: Subject, radius_km: float
) -> tuple[str | None, float | None]:
    d, e = driver.digest, exposed.digest
    if (
        d.usable_for_proximity
        and e.usable_for_proximity
        and None not in (d.lat, d.lon, e.lat, e.lon)
    ):
        assert d.lat is not None and d.lon is not None  # noqa: S101 - narrowed above
        assert e.lat is not None and e.lon is not None  # noqa: S101
        km = haversine_km(d.lat, d.lon, e.lat, e.lon)
        # Two precise points too far apart are not near each other, whatever the country.
        return ("point", km) if km <= radius_km else (None, km)
    if driver.countries() & exposed.countries():
        return ("country", None)
    return (None, None)


def signals_for(rule: Rule, driver: Subject, exposed: Subject) -> Signals | None:
    """Everything the labels are decided from, or None when the pair is outside the
    rule's window or geography."""
    lag = _lag_ok(rule, driver.digest, exposed.digest)
    if lag is None:
        return None
    proximity: str | None = None
    distance: float | None = None
    if rule.geography == "proximity":
        proximity, distance = _proximity(driver, exposed, hazard_radius_km(driver.digest))
        if proximity is None:
            return None
    orgs_d = driver.names("organization", "company")
    orgs_e = exposed.names("organization", "company")
    locs_d, locs_e = driver.names("location"), exposed.names("location")
    if driver.digest.place_name:
        locs_d.setdefault(driver.digest.place_name.casefold(), driver.digest.place_name)
    if exposed.digest.place_name:
        locs_e.setdefault(exposed.digest.place_name.casefold(), exposed.digest.place_name)
    inds_d, inds_e = driver.names("industry"), exposed.names("industry")
    terms: list[str] = []
    if rule.relation_type is RelationType.COMMODITY_EXPOSURE:
        for commodity, words in COMMODITIES.items():
            if _contains(driver.text, words) and _contains(exposed.text, words):
                terms.append(commodity)
    if rule.relation_type is RelationType.SOFTWARE_ECOSYSTEM_EXPOSURE:
        cves_d = {c.upper() for c in _CVE.findall(driver.text)}
        terms.extend(sorted(cves_d & {c.upper() for c in _CVE.findall(exposed.text)}))
    triggers = triggers_for(driver.digest)
    return Signals(
        distance_km=None if distance is None else round(distance, 1),
        lag_hours=round(lag, 1),
        proximity=proximity,
        shared_countries=tuple(sorted(driver.countries() & exposed.countries())),
        shared_entities=tuple(sorted(orgs_d[k] for k in orgs_d.keys() & orgs_e.keys())),
        shared_locations=tuple(sorted(locs_d[k] for k in locs_d.keys() & locs_e.keys())),
        shared_industries=tuple(sorted(inds_d[k] for k in inds_d.keys() & inds_e.keys())),
        shared_terms=tuple(terms),
        hazard_mentioned=tuple(_contains(exposed.text, triggers)),
        attribution=find_attribution(exposed, triggers),
    )


def label_for(rule: Rule, s: Signals) -> CorrelationLabel | None:
    """The label the signals earn under ``rule``; None when they are not enough."""
    documented = s.attribution is not None and not s.attribution.denied
    if s.attribution is not None and s.attribution.denied:
        return None
    match rule.relation_type:
        case RelationType.INFRASTRUCTURE_DISRUPTION:
            corroborated = bool(s.shared_entities or s.shared_locations or s.hazard_mentioned)
            if documented:
                return CorrelationLabel.DIRECTLY_DOCUMENTED
            if s.proximity == "point":
                return (
                    CorrelationLabel.STRONGLY_SUPPORTED
                    if corroborated
                    else CorrelationLabel.POTENTIAL_ASSOCIATION
                )
            # Country-level overlap only: one of the two has no precise point.
            return (
                CorrelationLabel.POTENTIAL_ASSOCIATION
                if corroborated
                else CorrelationLabel.HYPOTHESIS
            )
        case RelationType.COMMODITY_EXPOSURE:
            if not s.shared_terms:
                return None  # energy news and a market move at the same time: coincidence
            if documented:
                return CorrelationLabel.DIRECTLY_DOCUMENTED
            if s.shared_countries or s.shared_entities:
                return CorrelationLabel.STRONGLY_SUPPORTED
            return CorrelationLabel.POTENTIAL_ASSOCIATION
        case RelationType.SOFTWARE_ECOSYSTEM_EXPOSURE:
            if s.shared_terms:  # the same CVE identifier in both reports
                return CorrelationLabel.DIRECTLY_DOCUMENTED
            if s.shared_entities:
                if documented or s.lag_hours <= 7 * 24:
                    return CorrelationLabel.STRONGLY_SUPPORTED
                return CorrelationLabel.POTENTIAL_ASSOCIATION
            if s.shared_industries:
                return CorrelationLabel.HYPOTHESIS
            return None
        case RelationType.INDUSTRY_EXPOSURE:
            anchored = bool(s.shared_countries or s.shared_entities or s.shared_industries)
            if documented and anchored:
                return CorrelationLabel.DIRECTLY_DOCUMENTED
            if s.shared_countries and s.shared_entities:
                return CorrelationLabel.STRONGLY_SUPPORTED
            if s.shared_entities or (s.shared_countries and s.shared_industries):
                return CorrelationLabel.POTENTIAL_ASSOCIATION
            if s.shared_industries:
                return CorrelationLabel.HYPOTHESIS
            return None  # a shared country alone is never a relationship (ADR-0021)
    return None  # pragma: no cover - every relation type is handled above


def confidence_for(rule: Rule, label: CorrelationLabel, s: Signals) -> Decimal:
    floor, ceiling = LABEL_BANDS[label]
    window_hours = max(rule.after.total_seconds() / 3600, 1.0)
    value = floor + 0.04 * max(0.0, 1 - max(s.lag_hours, 0.0) / window_hours)
    if s.distance_km is not None:
        value += 0.04 * max(0.0, 1 - s.distance_km / WIDE_HAZARD_RADIUS_KM)
    extras = (
        len(s.shared_entities)
        + len(s.shared_locations)
        + len(s.shared_terms)
        + (1 if s.hazard_mentioned else 0)
    )
    value += 0.02 * min(extras, 3)
    return Decimal(min(value, ceiling)).quantize(Decimal("0.0001"))


_RELATION_WORDS: Final[Mapping[RelationType, str]] = {
    RelationType.INFRASTRUCTURE_DISRUPTION: "infrastructure disruption near a natural hazard",
    RelationType.COMMODITY_EXPOSURE: "commodity exposure to a supply disruption",
    RelationType.SOFTWARE_ECOSYSTEM_EXPOSURE: "software ecosystem exposure to a cyber threat",
    RelationType.INDUSTRY_EXPOSURE: "industry exposure to a trade restriction",
}


def _hours(hours: float) -> str:
    if abs(hours) < 48:
        return f"{abs(hours):.0f} h"
    return f"{abs(hours) / 24:.0f} days"


def explain(rule: Rule, label: CorrelationLabel, s: Signals) -> str:
    """Plain-language reasons, from the signals only. Causal wording only when a source
    documents the link, and then as the source's statement."""
    when = (
        f"it occurred {_hours(s.lag_hours)} after the driver"
        if s.lag_hours >= 0
        else f"it was reported {_hours(s.lag_hours)} before the driver's recorded time"
    )
    facts = [when]
    if s.proximity == "point" and s.distance_km is not None:
        facts.append(f"{s.distance_km:.0f} km away")
    elif s.proximity == "country":
        facts.append(f"in the same country ({', '.join(s.shared_countries[:3])})")
    elif s.shared_countries:
        facts.append(f"both name {', '.join(s.shared_countries[:3])}")
    if s.shared_entities:
        facts.append(f"both name {', '.join(s.shared_entities[:3])}")
    if s.shared_locations:
        facts.append(f"both mention {', '.join(s.shared_locations[:3])}")
    if s.shared_terms:
        facts.append(f"both concern {', '.join(s.shared_terms[:3])}")
    if s.shared_industries and label is CorrelationLabel.HYPOTHESIS:
        facts.append(f"both touch the {', '.join(s.shared_industries[:2])} industry")
    if s.hazard_mentioned and label is not CorrelationLabel.DIRECTLY_DOCUMENTED:
        facts.append(f"its report mentions {', '.join(s.hazard_mentioned[:2])}")
    head = f"Possible {_RELATION_WORDS[rule.relation_type]}: {'; '.join(facts)}."
    if label is CorrelationLabel.DIRECTLY_DOCUMENTED:
        if s.attribution is not None:
            return f'{head} A source attributes it: "{s.attribution.excerpt}"'[:1500]
        return f"{head} Both reports cite the same identifier."[:1500]
    tail = {
        CorrelationLabel.STRONGLY_SUPPORTED: (
            "No source states a cause; the shared details make this a strong association to"
            " review, not a causal finding."
        ),
        CorrelationLabel.POTENTIAL_ASSOCIATION: (
            "Only timing, place and category fit; this is a potential association, not a cause."
        ),
        CorrelationLabel.HYPOTHESIS: "Weak signal only; treat this as a hypothesis to check.",
    }[label]
    return f"{head} {tail}"[:1500]


def evaluate(rule: Rule, driver: Subject, exposed: Subject, *, now: datetime) -> Correlation | None:
    """The correlation ``driver`` -> ``exposed`` under ``rule``, or None."""
    d, e = driver.digest, exposed.digest
    if d.id == e.id or "retracted" in (d.status, e.status):
        return None
    if d.cluster_id is not None and d.cluster_id == e.cluster_id:
        return None  # reports of one incident: deduplication's business, not correlation
    if not (rule.matches_driver(d) and rule.matches_exposed(e)):
        return None
    signals = signals_for(rule, driver, exposed)
    if signals is None:
        return None
    label = label_for(rule, signals)
    if label is None:
        return None
    attribution = signals.attribution
    supporting = set(d.source_record_ids) | set(e.source_record_ids)
    evidence: dict[str, object] = {
        "rule": rule.description,
        "lag_hours": signals.lag_hours,
        "distance_km": signals.distance_km,
        "proximity": signals.proximity,
        "shared_countries": list(signals.shared_countries),
        "shared_entities": list(signals.shared_entities[:10]),
        "shared_locations": list(signals.shared_locations[:10]),
        "shared_industries": list(signals.shared_industries[:5]),
        "shared_terms": list(signals.shared_terms[:10]),
        "hazard_mentioned": list(signals.hazard_mentioned[:5]),
        "attribution_excerpt": attribution.excerpt if attribution else None,
        "attribution_record_id": (
            str(attribution.source_record_id)
            if attribution and attribution.source_record_id
            else None
        ),
    }
    return Correlation(
        from_event_id=d.id,
        to_event_id=e.id,
        relation_type=rule.relation_type,
        label=label,
        confidence=confidence_for(rule, label, signals),
        explanation=explain(rule, label, signals),
        evidence=evidence,
        supporting_record_ids=tuple(sorted(supporting)),
        evaluated_at=now,
        expires_at=now + LABEL_TTL[label],
        signals=signals,
    )


def correlate(first: Subject, second: Subject, *, now: datetime) -> list[Correlation]:
    """Every correlation between two events, in either direction (one per relation type
    and direction)."""
    found: list[Correlation] = []
    for rule in RULES:
        for driver, exposed in ((first, second), (second, first)):
            correlation = evaluate(rule, driver, exposed, now=now)
            if correlation is not None:
                found.append(correlation)
    return found


def rules_touching(digest: EventDigest) -> list[tuple[Rule, str]]:
    """Rules in which the event can take part, with its role ("driver" or "exposed")."""
    roles: list[tuple[Rule, str]] = []
    for rule in RULES:
        if rule.matches_driver(digest):
            roles.append((rule, "driver"))
        if rule.matches_exposed(digest):
            roles.append((rule, "exposed"))
    return roles


__all__ = [
    "COMMODITIES",
    "CORRELATION_VERSION",
    "LABEL_BANDS",
    "LABEL_TTL",
    "RULES",
    "TRIGGERS",
    "Attribution",
    "Correlation",
    "CorrelationLabel",
    "Entity",
    "RelationType",
    "Rule",
    "Signals",
    "Subject",
    "correlate",
    "evaluate",
    "explain",
    "find_attribution",
    "hazard_radius_km",
    "label_for",
    "rules_touching",
    "triggers_for",
]
