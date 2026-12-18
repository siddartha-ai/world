"""The deterministic deduplication engine (ADR-0021, docs/architecture/enrichment.md).

``compare`` decides whether two reports describe the same real-world event,
using only enrichment: normalized titles, provider identifiers, geographic
proximity, event timestamps and overlap of named organizations and people.
It is a pure function; the same pair always gets the same decision, and every
decision carries its signals and a plain-language rationale.

Rules, applied in order (the first that applies decides):

1. **Blocked -> distinct.** Different category, different subcategory, times
   further apart than the category allows, or points further apart than
   their precision allows. Sharing a country never counts as being near.
2. **Shared provider identifier -> duplicate.** A source record or a provider
   cross-reference id (e.g. one USGS network id) appears in both.
3. **Same title, time and place -> duplicate**, unless the reports name
   different actors (both name organizations or people, none in common).
4. **Weighted score -> near duplicate** when the score is at least
   ``NEAR_DUPLICATE_SCORE``, titles are similar, both points are usable for
   proximity and within range, and actors do not conflict.
5. **Possible duplicate** (recorded for review, never grouped) when the score
   is at least ``POSSIBLE_DUPLICATE_SCORE`` but rule 4 cannot confirm it,
   e.g. one report has no usable point.
6. Otherwise **distinct**.

Only duplicates and near duplicates are grouped.
"""

import math
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import ROUND_HALF_EVEN, Decimal
from typing import Any, Final

from worldnexus.modules.events.enrichment import Enrichment
from worldnexus.modules.events.models import DecisionOutcome, DecisionRule, LocationPrecision

DEDUP_VERSION: Final = "1"

NEAR_DUPLICATE_SCORE: Final = 0.70
POSSIBLE_DUPLICATE_SCORE: Final = 0.50
MIN_TITLE_SIMILARITY: Final = 0.50
WEIGHTS: Final = {"title": 0.35, "proximity": 0.25, "time": 0.20, "actors": 0.20}
EARTH_RADIUS_KM: Final = 6371.0088


@dataclass(frozen=True, slots=True)
class MatchRule:
    """How close in time and space two reports of one kind of event must be."""

    time_tolerance: timedelta  # for instants
    day_tolerance: int  # for day-precision events: calendar days apart
    radius_km: dict[LocationPrecision, float]  # by the coarser precision of the pair


_DEFAULT_RADII: Final = {
    LocationPrecision.EXACT: 25.0,
    LocationPrecision.CITY: 25.0,
    LocationPrecision.REGION: 100.0,
}
DEFAULT_RULE: Final = MatchRule(timedelta(hours=3), 1, _DEFAULT_RADII)
# (category, subcategory) or (category, None) -> rule. Tuned to each source's precision:
# networks report one earthquake's origin within seconds and tens of km of each other;
# a forecast for one day is a different event from the next day's.
MATCH_RULES: Final[dict[tuple[str, str | None], MatchRule]] = {
    ("natural-disaster", "earthquake"): MatchRule(
        timedelta(minutes=2), 0, {**_DEFAULT_RADII, LocationPrecision.EXACT: 100.0}
    ),
    ("weather", None): MatchRule(timedelta(hours=3), 0, _DEFAULT_RADII),
}
MAX_RADIUS_KM: Final = max(
    radius for rule in (DEFAULT_RULE, *MATCH_RULES.values()) for radius in rule.radius_km.values()
)
MAX_TIME_WINDOW: Final = max(
    max(rule.time_tolerance, timedelta(days=rule.day_tolerance + 1))
    for rule in (DEFAULT_RULE, *MATCH_RULES.values())
)

_PRECISION_ORDER: Final = (
    LocationPrecision.EXACT,
    LocationPrecision.CITY,
    LocationPrecision.REGION,
    LocationPrecision.COUNTRY,
)


def match_rule(category: str, subcategory: str | None) -> MatchRule:
    return (
        MATCH_RULES.get((category, subcategory))
        or MATCH_RULES.get((category, None))
        or DEFAULT_RULE
    )


@dataclass(frozen=True, slots=True)
class MatchProfile:
    """What the engine needs to know about one report."""

    category: str
    subcategory: str | None
    normalized_title: str
    title_tokens: frozenset[str]
    occurred_at: datetime
    day_precision: bool
    lat: float | None
    lon: float | None
    precision: LocationPrecision | None
    usable_for_proximity: bool
    actor_keys: frozenset[str]
    identifiers: frozenset[str]
    country_codes: frozenset[str]

    @classmethod
    def from_enrichment(cls, enrichment: Enrichment) -> "MatchProfile":
        location = enrichment.location
        return cls(
            category=enrichment.category.category,
            subcategory=enrichment.category.subcategory,
            normalized_title=enrichment.normalized_title,
            title_tokens=frozenset(enrichment.title_tokens),
            occurred_at=enrichment.occurred_at,
            day_precision=enrichment.day_precision,
            lat=location.lat,
            lon=location.lon,
            precision=location.precision,
            usable_for_proximity=location.usable_for_proximity,
            actor_keys=enrichment.actor_keys,
            identifiers=frozenset(enrichment.identifiers),
            country_codes=frozenset(enrichment.country_codes),
        )


@dataclass(frozen=True, slots=True)
class Signals:
    title_similarity: float
    same_title: bool
    distance_km: float | None
    radius_km: float | None
    proximity_score: float | None  # None: no usable points to compare
    time_delta_seconds: float
    day_precision: bool  # compared as calendar days
    time_score: float | None  # None: outside tolerance
    actor_similarity: float | None  # None: one side names no actors
    actor_conflict: bool
    shared_identifiers: tuple[str, ...]
    shared_countries: tuple[str, ...]
    score: float

    def as_dict(self) -> dict[str, Any]:
        def rounded(value: float | None) -> float | None:
            return None if value is None else round(value, 4)

        return {
            "title_similarity": rounded(self.title_similarity),
            "same_title": self.same_title,
            "distance_km": rounded(self.distance_km),
            "radius_km": self.radius_km,
            "proximity_score": rounded(self.proximity_score),
            "time_delta_seconds": round(self.time_delta_seconds, 1),
            "day_precision": self.day_precision,
            "time_score": rounded(self.time_score),
            "actor_similarity": rounded(self.actor_similarity),
            "actor_conflict": self.actor_conflict,
            "shared_identifiers": list(self.shared_identifiers),
            "shared_countries": list(self.shared_countries),
            "score": rounded(self.score),
        }


@dataclass(frozen=True, slots=True)
class Decision:
    outcome: DecisionOutcome
    rule: DecisionRule
    score: Decimal
    signals: Signals
    rationale: str


def compare(subject: MatchProfile, candidate: MatchProfile) -> Decision:
    """Decide whether ``candidate`` reports the same event as ``subject``."""
    rule = match_rule(subject.category, subject.subcategory or candidate.subcategory)
    signals = _signals(subject, candidate, rule)

    def decide(outcome: DecisionOutcome, decision_rule: DecisionRule, why: str) -> Decision:
        return Decision(
            outcome=outcome,
            rule=decision_rule,
            score=_decimal(signals.score),
            signals=signals,
            rationale=f"{why}{_country_note(signals, outcome)}",
        )

    if subject.category != candidate.category:
        return decide(
            DecisionOutcome.DISTINCT,
            DecisionRule.BLOCKED_CATEGORY,
            f"different categories ({subject.category} vs {candidate.category})",
        )
    if (
        subject.subcategory is not None
        and candidate.subcategory is not None
        and subject.subcategory != candidate.subcategory
    ):
        return decide(
            DecisionOutcome.DISTINCT,
            DecisionRule.BLOCKED_SUBCATEGORY,
            f"different subcategories ({subject.subcategory} vs {candidate.subcategory})",
        )
    if signals.time_score is None:
        return decide(
            DecisionOutcome.DISTINCT,
            DecisionRule.BLOCKED_TIME,
            f"occurred {_when(signals)}, more than {_tolerance(subject, candidate, rule)} allowed",
        )
    if (
        signals.distance_km is not None
        and signals.radius_km is not None
        and signals.distance_km > signals.radius_km
    ):
        return decide(
            DecisionOutcome.DISTINCT,
            DecisionRule.BLOCKED_DISTANCE,
            f"{signals.distance_km:.1f} km apart, more than {signals.radius_km:g} km allowed "
            "for their location precision",
        )
    if signals.shared_identifiers:
        return decide(
            DecisionOutcome.DUPLICATE,
            DecisionRule.SHARED_IDENTIFIER,
            "share provider identifier " + ", ".join(signals.shared_identifiers[:5]),
        )
    near = signals.proximity_score is not None
    if signals.same_title and near and not signals.actor_conflict:
        return decide(
            DecisionOutcome.DUPLICATE,
            DecisionRule.SAME_TITLE_TIME_PLACE,
            f"same normalized title, {_when(signals)}, {signals.distance_km or 0:.1f} km apart",
        )
    summary = _summary(signals)
    if (
        signals.score >= NEAR_DUPLICATE_SCORE
        and signals.title_similarity >= MIN_TITLE_SIMILARITY
        and near
        and not signals.actor_conflict
    ):
        return decide(
            DecisionOutcome.NEAR_DUPLICATE,
            DecisionRule.WEIGHTED_SCORE,
            f"score {signals.score:.2f} >= {NEAR_DUPLICATE_SCORE}: {summary}",
        )
    if signals.score >= POSSIBLE_DUPLICATE_SCORE:
        reasons = []
        if not near:
            reasons.append("no usable points to confirm they are at the same place")
        if signals.actor_conflict:
            reasons.append("they name different actors")
        if signals.title_similarity < MIN_TITLE_SIMILARITY:
            reasons.append("titles differ")
        if signals.score < NEAR_DUPLICATE_SCORE:
            reasons.append(f"score below {NEAR_DUPLICATE_SCORE}")
        return decide(
            DecisionOutcome.POSSIBLE_DUPLICATE,
            DecisionRule.NEEDS_REVIEW,
            f"score {signals.score:.2f}: {summary}; not grouped because " + " and ".join(reasons),
        )
    return decide(
        DecisionOutcome.DISTINCT,
        DecisionRule.LOW_SIMILARITY,
        f"score {signals.score:.2f} < {POSSIBLE_DUPLICATE_SCORE}: {summary}",
    )


# --- signals --------------------------------------------------------------------------


def _signals(subject: MatchProfile, candidate: MatchProfile, rule: MatchRule) -> Signals:
    title_similarity = jaccard(subject.title_tokens, candidate.title_tokens)
    if not subject.title_tokens and not candidate.title_tokens:
        title_similarity = 1.0 if subject.normalized_title == candidate.normalized_title else 0.0
    distance, radius, proximity = _proximity(subject, candidate, rule)
    delta = abs((subject.occurred_at - candidate.occurred_at).total_seconds())
    time_score = _time_score(subject, candidate, rule, delta)
    actor_similarity: float | None = None
    if subject.actor_keys and candidate.actor_keys:
        actor_similarity = jaccard(subject.actor_keys, candidate.actor_keys)
    parts = {"title": title_similarity, "proximity": proximity, "time": time_score}
    parts["actors"] = actor_similarity
    available = {name: value for name, value in parts.items() if value is not None}
    total_weight = sum(WEIGHTS[name] for name in available)
    score = (
        sum(WEIGHTS[name] * value for name, value in available.items()) / total_weight
        if total_weight
        else 0.0
    )
    return Signals(
        title_similarity=title_similarity,
        same_title=bool(subject.normalized_title)
        and subject.normalized_title == candidate.normalized_title,
        distance_km=distance,
        radius_km=radius,
        proximity_score=proximity,
        time_delta_seconds=delta,
        day_precision=subject.day_precision or candidate.day_precision,
        time_score=time_score,
        actor_similarity=actor_similarity,
        actor_conflict=actor_similarity == 0.0,
        shared_identifiers=tuple(sorted(subject.identifiers & candidate.identifiers)),
        shared_countries=tuple(sorted(subject.country_codes & candidate.country_codes)),
        score=score,
    )


def jaccard(left: frozenset[str], right: frozenset[str]) -> float:
    union = left | right
    return len(left & right) / len(union) if union else 0.0


def haversine_km(*, lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in kilometres on a spherical Earth (mean radius)."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi, d_lambda = phi2 - phi1, math.radians(lon2 - lon1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(min(1.0, math.sqrt(a)))


def _proximity(
    subject: MatchProfile, candidate: MatchProfile, rule: MatchRule
) -> tuple[float | None, float | None, float | None]:
    if not (
        subject.usable_for_proximity
        and candidate.usable_for_proximity
        and subject.lat is not None
        and subject.lon is not None
        and candidate.lat is not None
        and candidate.lon is not None
        and subject.precision is not None
        and candidate.precision is not None
    ):
        return None, None, None
    coarser = max(subject.precision, candidate.precision, key=_PRECISION_ORDER.index)
    radius = rule.radius_km[coarser]
    distance = haversine_km(
        lat1=subject.lat, lon1=subject.lon, lat2=candidate.lat, lon2=candidate.lon
    )
    return distance, radius, max(0.0, 1.0 - distance / radius)


def _time_score(
    subject: MatchProfile, candidate: MatchProfile, rule: MatchRule, delta_seconds: float
) -> float | None:
    if subject.day_precision or candidate.day_precision:
        days = abs((subject.occurred_at.date() - candidate.occurred_at.date()).days)
        if days > rule.day_tolerance:
            return None
        return 1.0 / (days + 1)
    tolerance = rule.time_tolerance.total_seconds()
    if delta_seconds > tolerance:
        return None
    return 1.0 - delta_seconds / tolerance


# --- wording ---------------------------------------------------------------------------


def _decimal(score: float) -> Decimal:
    return Decimal(str(min(1.0, max(0.0, score)))).quantize(
        Decimal("0.0001"), rounding=ROUND_HALF_EVEN
    )


def _duration(seconds: float) -> str:
    if seconds < 120:
        return f"{seconds:.0f} s"
    if seconds < 3 * 3600:
        return f"{seconds / 60:.0f} min"
    if seconds < 3 * 86400:
        return f"{seconds / 3600:.1f} h"
    return f"{seconds / 86400:.1f} days"


def _when(signals: Signals) -> str:
    if signals.day_precision:
        days = round(signals.time_delta_seconds / 86400)
        return "on the same day" if days == 0 else f"{days} day(s) apart"
    return f"{_duration(signals.time_delta_seconds)} apart"


def _tolerance(subject: MatchProfile, candidate: MatchProfile, rule: MatchRule) -> str:
    if subject.day_precision or candidate.day_precision:
        return "the same day" if rule.day_tolerance == 0 else f"{rule.day_tolerance} day(s)"
    return _duration(rule.time_tolerance.total_seconds())


def _summary(signals: Signals) -> str:
    parts = [f"title similarity {signals.title_similarity:.2f}"]
    if signals.distance_km is not None:
        parts.append(f"{signals.distance_km:.1f} km apart")
    else:
        parts.append("no usable points")
    parts.append(_when(signals))
    if signals.actor_similarity is not None:
        parts.append(f"actor overlap {signals.actor_similarity:.2f}")
    return ", ".join(parts)


def _country_note(signals: Signals, outcome: DecisionOutcome) -> str:
    if signals.shared_countries and not outcome.groups:
        return (
            f" (both mention {', '.join(signals.shared_countries)}; a shared country alone is "
            "never evidence of the same event)"
        )
    return ""


__all__ = [
    "DEDUP_VERSION",
    "MATCH_RULES",
    "MAX_RADIUS_KM",
    "MAX_TIME_WINDOW",
    "Decision",
    "DecisionOutcome",
    "DecisionRule",
    "MatchProfile",
    "MatchRule",
    "Signals",
    "compare",
    "haversine_km",
    "jaccard",
    "match_rule",
]
