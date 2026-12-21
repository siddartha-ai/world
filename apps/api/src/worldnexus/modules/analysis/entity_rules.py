"""Deterministic named-entity extraction for English text. Pure functions.

Finds countries (ISO 3166 names, via ``geo``; also in the text's own language
when it is one of ``geo.TRANSLATED_NAME_LANGUAGES``, ADR-0039), organizations and companies
(capitalized names with an organization word or a company suffix), people
(capitalized names after a title such as "President"), places (capitalized
names after "in"/"near", uncertain), industries (keyword lexicon) and explicit
dates. Every mention has its character span in the input and the text exactly
as written there: nothing is inferred that is not in the text. Names the
source itself supplied (GDELT actors, the place name) are added with
``method=source`` and located in the text when they appear.

Rules are versioned (``RULES_VERSION``): change a pattern, bump the version.
"""

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from functools import cache
from typing import Final

from worldnexus.modules.geo import countries_in_text, country_name, normalize_country

RULES_VERSION: Final = "r3"

ENTITY_TYPES: Final = (
    "country",
    "location",
    "organization",
    "company",
    "person",
    "industry",
    "date",
)

_CAP = r"(?:[A-Z][\w'&.-]*|[A-Z]{2,})"
_CONNECT = r"(?:(?:\s+(?:of|for|the|and|on|de|du|al|el))+\s+|\s+)"
_ORG_WORDS: Final = (
    "Ministry|Agency|Army|Police|Council|Union|Organization|Organisation|Bank|University|"
    "Party|Survey|Service|Services|Committee|Commission|Department|Authority|Institute|Court|"
    "Navy|Forces|Force|Guard|Office|Administration|Association|Federation|Fund|Programme|"
    "Program|Centre|Center|Parliament|Congress|Senate|Assembly|Coalition|Alliance|Front|"
    "Movement|Brigade|Cabinet|Secretariat|Observatory|Network|Foundation|Hospital|Clinic"
)
_ORG_WORD_SET: Final = frozenset(_ORG_WORDS.split("|"))
_NAME_TYPES: Final = frozenset({"organization", "company"})
_COMPANY_SUFFIX: Final = (
    r"Inc\.?|Corp\.?|Corporation|Ltd\.?|Limited|LLC|plc|PLC|AG|S\.A\.|SA|GmbH|N\.V\.|"
    r"Co\.|Group|Holdings|Technologies|Airlines|Airways|Motors|Energy|Petroleum|Pharmaceuticals"
)
_ORG = re.compile(
    rf"\b((?:{_CAP}{_CONNECT}){{0,6}}(?:{_ORG_WORDS})(?:{_CONNECT}{_CAP}){{0,4}})"
    rf"(?:\s+\(([A-Z]{{2,8}})\))?"
)
_COMPANY = re.compile(rf"\b((?:{_CAP}\s+){{1,4}}(?:{_COMPANY_SUFFIX}))(?![\w])")
_TITLES: Final = (
    "President|Prime Minister|Minister|Foreign Minister|Defence Minister|Defense Minister|"
    "Chancellor|King|Queen|Prince|Princess|Senator|Sen\\.|Governor|Gov\\.|Mayor|CEO|"
    "Chief Executive|Chairman|Chairwoman|Secretary|Secretary-General|General|Gen\\.|"
    "Mr\\.|Mrs\\.|Ms\\.|Dr\\.|Pope|Ayatollah|Sheikh|Spokesperson|Spokesman|Spokeswoman"
)
_PERSON = re.compile(
    rf"\b(?:{_TITLES})\s+((?:[A-Z][a-z'\-]+|[A-Z]\.)(?:\s+(?:[A-Z][a-z'\-]+|[A-Z]\.)){{0,3}})"
)
_PLACE = re.compile(
    r"\b(?:in|near|at|outside|off)\s+((?:[A-Z][a-z'\-]+)(?:[\s-][A-Z][a-z'\-]+){0,3})"
)
_MONTHS: Final = {
    m: i + 1
    for i, m in enumerate(
        [
            "january",
            "february",
            "march",
            "april",
            "may",
            "june",
            "july",
            "august",
            "september",
            "october",
            "november",
            "december",
        ]
    )
}
_MONTH_RE = "|".join(m.capitalize() for m in _MONTHS)
_DATE_ISO = re.compile(
    r"\b(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2})(?::(\d{2}))?\s*(Z|UTC|GMT)?)?\b"
)
_DATE_MDY = re.compile(rf"\b({_MONTH_RE})\s+(\d{{1,2}}),\s+(\d{{4}})\b")
_DATE_DMY = re.compile(rf"\b(\d{{1,2}})\s+({_MONTH_RE})\s+(\d{{4}})\b")
_DATE_RELATIVE = re.compile(
    r"\b(today|yesterday|tomorrow|tonight|on (?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)"
    r"|last (?:week|month|night)|this (?:morning|week|month))\b",
    re.IGNORECASE,
)

INDUSTRIES: Final[Mapping[str, tuple[str, ...]]] = {
    "energy": (r"oil", r"gas", r"crude", r"refiner(y|ies)", r"power plants?", r"electricity",
               r"energy", r"coal", r"lng", r"pipelines?", r"solar", r"wind farms?", r"nuclear power"),
    "finance": (r"banks?", r"banking", r"stock market", r"investors?", r"bonds?", r"insurers?",
                r"insurance", r"hedge funds?", r"lenders?"),
    "shipping": (r"shipping", r"vessels?", r"ports?", r"containers?", r"freight", r"tankers?",
                 r"cargo"),
    "aviation": (r"airlines?", r"airports?", r"aircraft", r"flights?", r"aviation"),
    "technology": (r"software", r"semiconductors?", r"chips?", r"cloud", r"tech(nology)? (firm|company|companies|sector)",
                   r"internet", r"data cent(er|re)s?", r"artificial intelligence", r"\bai\b"),
    "telecommunications": (r"telecom(munications)?", r"mobile networks?", r"broadband",
                           r"undersea cables?", r"5g"),
    "agriculture": (r"farmers?", r"crops?", r"harvest", r"wheat", r"grain", r"livestock",
                    r"agricultur(e|al)", r"fertili[sz]ers?"),
    "mining": (r"mines?", r"mining", r"miners?", r"copper", r"lithium", r"gold"),
    "healthcare": (r"hospitals?", r"vaccines?", r"pharmaceuticals?", r"drugmakers?", r"healthcare",
                   r"patients"),
    "defense": (r"defen[cs]e (industry|contractors?|firms?)", r"weapons? makers?", r"arms (deal|exports?|industry)",
                r"munitions"),
    "manufacturing": (r"factor(y|ies)", r"manufactur(ing|ers?)", r"automakers?", r"car makers?",
                      r"steel"),
    "tourism": (r"touris(m|ts)", r"hotels?", r"cruise"),
    "transport": (r"railways?", r"trains?", r"trucking", r"highways?", r"logistics"),
    "retail": (r"retail(ers)?", r"supermarkets?", r"consumer spending"),
}  # fmt: skip

# The industries the extractor recognises, also offered by the Scenario Lab (ADR-0032).
INDUSTRY_NAMES: Final[tuple[str, ...]] = tuple(INDUSTRIES)

# Words that look like names at a sentence start but are not.
_STOP_NAMES: Final = frozenset(
    [
        "The",
        "A",
        "An",
        "This",
        "That",
        "These",
        "Those",
        "It",
        "He",
        "She",
        "They",
        "We",
        "I",
        "In",
        "On",
        "At",
        "For",
        "After",
        "Before",
        "When",
        "While",
        "Officials",
        "Police",
        "Residents",
        "Authorities",
        "Witnesses",
        "Local",
    ]
)


@dataclass(frozen=True, slots=True)
class Mention:
    entity_type: str
    text: str  # exactly as written in the input (or as the source supplied it)
    normalized: str
    start: int | None
    end: int | None
    confidence: Decimal
    uncertain: bool
    method: str  # rule | source | gazetteer
    attributes: dict[str, object] = field(default_factory=dict)


def _norm(value: str) -> str:
    return " ".join(value.split()).strip(" .,;:'\"").strip()


@cache
def _industry_patterns() -> tuple[tuple[str, re.Pattern[str]], ...]:
    return tuple(
        (industry, re.compile(rf"(?<![\w-])(?:{'|'.join(cues)})(?![\w-])", re.IGNORECASE))
        for industry, cues in INDUSTRIES.items()
    )


def _find(text: str, needle: str) -> tuple[int, int] | None:
    if not needle:
        return None
    match = re.search(rf"(?<!\w){re.escape(needle)}(?!\w)", text, re.IGNORECASE)
    return (match.start(), match.end()) if match else None


def _countries(text: str, language: str | None = None) -> list[Mention]:
    found: list[Mention] = []
    seen: set[tuple[str, int]] = set()
    for match in countries_in_text(text, language=language):
        span = (match.start, match.end) if match.start is not None and match.end else None
        key = (match.alpha2, span[0] if span else -1)
        if key in seen:
            continue
        seen.add(key)
        # Words that are also ordinary words (Chad, Jordan, Turkey) are uncertain mentions.
        ambiguous = match.matched in {"chad", "jordan", "turkey", "georgia", "niger", "guinea"}
        surface = text[span[0] : span[1]] if span else match.matched
        found.append(
            Mention(
                "country",
                surface,
                country_name(match.alpha2) or match.alpha2,
                span[0] if span else None,
                span[1] if span else None,
                Decimal("0.6000") if ambiguous else Decimal("0.9500"),
                ambiguous,
                "gazetteer",
                {"iso_alpha2": match.alpha2, "match_kind": match.kind.value},
            )
        )
    return found


def _regex_mentions(
    text: str, pattern: re.Pattern[str], entity_type: str, confidence: str, *, uncertain: bool
) -> list[Mention]:
    found: list[Mention] = []
    for match in pattern.finditer(text):
        surface = match.group(1).rstrip(" .,;:")
        start = match.start(1)
        # A name never spans a sentence end ("Norway. The Coastal Administration").
        boundary = surface.rfind(". ")
        if boundary != -1:
            start += boundary + 2
            surface = surface[boundary + 2 :]
        # "the Central Bank" is the Central Bank: the article is not part of the name.
        if entity_type in {"organization", "location"} and surface[:4] in {"The ", "the "}:
            start += 4
            surface = surface[4:]
        words = surface.split()
        if not words or (words[0] in _STOP_NAMES and len(words) == 1):
            continue
        # "General Hospital" is not General Hospital the person.
        if entity_type == "person" and words[-1] in _ORG_WORD_SET:
            continue
        attributes: dict[str, object] = {}
        if entity_type == "organization" and match.lastindex and match.lastindex >= 2:
            acronym = match.group(2)
            if acronym:
                attributes["acronym"] = acronym
        found.append(
            Mention(
                entity_type,
                surface,
                _norm(surface),
                start,
                start + len(surface),
                Decimal(confidence),
                uncertain,
                "rule",
                attributes,
            )
        )
    return found


def _dates(text: str) -> list[Mention]:
    found: list[Mention] = []
    for match in _DATE_ISO.finditer(text):
        year, month, day = int(match.group(1)), int(match.group(2)), int(match.group(3))
        try:
            hour = int(match.group(4)) if match.group(4) else 0
            minute = int(match.group(5)) if match.group(5) else 0
            second = int(match.group(6)) if match.group(6) else 0
            value = datetime(year, month, day, hour, minute, second, tzinfo=UTC)
        except ValueError:
            continue
        has_time = bool(match.group(4))
        explicit_zone = bool(match.group(7))
        found.append(
            Mention(
                "date",
                match.group(0),
                value.date().isoformat() if not has_time else value.isoformat(),
                match.start(),
                match.end(),
                Decimal("0.9500") if not has_time or explicit_zone else Decimal("0.7000"),
                has_time and not explicit_zone,
                "rule",
                {
                    "resolved": value.date().isoformat() if not has_time else value.isoformat(),
                    "precision": "second" if has_time else "day",
                    "timezone_assumed": has_time and not explicit_zone,
                },
            )
        )
    for pattern, order in ((_DATE_MDY, "mdy"), (_DATE_DMY, "dmy")):
        for match in pattern.finditer(text):
            if order == "mdy":
                month_name, day_text, year_text = match.group(1), match.group(2), match.group(3)
            else:
                day_text, month_name, year_text = match.group(1), match.group(2), match.group(3)
            try:
                value = datetime(
                    int(year_text), _MONTHS[month_name.lower()], int(day_text), tzinfo=UTC
                )
            except ValueError:
                continue
            found.append(
                Mention(
                    "date",
                    match.group(0),
                    value.date().isoformat(),
                    match.start(),
                    match.end(),
                    Decimal("0.9500"),
                    False,
                    "rule",
                    {"resolved": value.date().isoformat(), "precision": "day"},
                )
            )
    for match in _DATE_RELATIVE.finditer(text):
        found.append(
            Mention(
                "date",
                match.group(0),
                match.group(0).lower(),
                match.start(),
                match.end(),
                Decimal("0.5000"),
                True,
                "rule",
                {
                    "relative": True,
                    "resolved": None,
                    "precision": None,
                    "reason": "relative to an unknown reference time",
                },
            )
        )
    return found


def _industries(text: str) -> list[Mention]:
    found: list[Mention] = []
    for industry, pattern in _industry_patterns():
        match = pattern.search(text)
        if match:
            found.append(
                Mention(
                    "industry",
                    match.group(0),
                    industry,
                    match.start(),
                    match.end(),
                    Decimal("0.6000"),
                    True,
                    "rule",
                    {"cue": match.group(0).lower()},
                )
            )
    return found


def _overlaps(a: Mention, b: Mention) -> bool:
    if a.start is None or b.start is None or a.end is None or b.end is None:
        return False
    return a.start < b.end and b.start < a.end


def _dedupe(mentions: Iterable[Mention]) -> list[Mention]:
    """One mention per (type, normalized) and no overlapping spans across name types;
    more specific types win (company over organization, person over place)."""
    priority = {"date": 0, "company": 1, "person": 2, "organization": 3, "country": 4,
                "location": 5, "industry": 9}  # fmt: skip
    kept: list[Mention] = []
    seen: set[tuple[str, str]] = set()
    for mention in sorted(
        mentions, key=lambda m: (priority.get(m.entity_type, 8), m.start or 0, -(m.end or 0))
    ):
        key = (mention.entity_type, mention.normalized.casefold())
        if key in seen:
            continue
        if mention.entity_type != "industry" and any(
            k.entity_type != "industry"
            and _overlaps(k, mention)
            # A country inside a name ("Central Bank of Norway") is still named.
            and not (mention.entity_type == "country" and k.entity_type in _NAME_TYPES)
            for k in kept
        ):
            continue
        seen.add(key)
        kept.append(mention)
    return sorted(kept, key=lambda m: (m.start if m.start is not None else 10**9, m.entity_type))


def extract_entities(
    text: str,
    *,
    source_organizations: Iterable[str] = (),
    source_persons: Iterable[str] = (),
    source_places: Iterable[str] = (),
    language: str | None = None,
) -> list[Mention]:
    """Entities in ``text`` plus those the source supplied, deduplicated, in text order.

    ``language`` is the text's identified language (BCP 47); country names are
    also matched in it when ``geo`` has that language's names.
    """
    mentions: list[Mention] = []
    mentions += _dates(text)
    mentions += _regex_mentions(text, _COMPANY, "company", "0.8000", uncertain=False)
    mentions += _regex_mentions(text, _PERSON, "person", "0.8500", uncertain=False)
    mentions += _regex_mentions(text, _ORG, "organization", "0.7500", uncertain=False)
    mentions += _countries(text, language)
    for place in _regex_mentions(text, _PLACE, "location", "0.5000", uncertain=True):
        if normalize_country(place.text) is None:  # countries are reported as countries
            mentions.append(place)
    for kind, names in (
        ("organization", source_organizations),
        ("person", source_persons),
        ("location", source_places),
    ):
        for name in names:
            clean = _norm(name)
            if not clean:
                continue
            span = _find(text, clean)
            mentions.append(
                Mention(
                    kind,
                    text[span[0] : span[1]] if span else clean,
                    clean,
                    span[0] if span else None,
                    span[1] if span else None,
                    Decimal("0.9000"),
                    False,
                    "source",
                    {"supplied_by": "source record"},
                )
            )
    mentions += _industries(text)
    return _dedupe(mentions)


__all__ = ["ENTITY_TYPES", "INDUSTRIES", "RULES_VERSION", "Mention", "extract_entities"]
