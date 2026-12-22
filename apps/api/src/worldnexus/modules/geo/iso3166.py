"""ISO 3166 country identifiers: normalization, and finding countries in place names and text.

The country list is ISO 3166-1 as published in Debian's ``iso-codes`` data,
read through the ``pycountry`` package (docs/data-sources/iso-3166.md,
ADR-0021). Nothing here calls the network.

Matching is deterministic and conservative:

- codes are matched only in their own format (two letters = alpha-2, three
  letters = alpha-3, three digits = numeric); FIPS 10-4 codes, which GDELT
  uses for locations and which collide with ISO (FIPS ``AU`` is Austria), are
  never read as ISO codes;
- names are compared after Unicode and punctuation normalization; a name that
  could mean more than one country (``Korea``) is not matched at all;
- ``COMMON_NAME_ALIASES`` holds the few common English short names that ISO
  does not list (``Russia`` for the ``Russian Federation``). It is WorldNexus's
  own controlled vocabulary, like the event taxonomy, and every target must be
  an ISO code (checked by tests);
- country names in the selected additional languages (``TRANSLATED_NAME_LANGUAGES``)
  come from the ``iso-codes`` translations that ship with ``pycountry``, plus the
  few common short names in ``COMMON_NAME_ALIASES_BY_LANGUAGE``; they are matched
  only when the caller says the text is in that language (ADR-0039);
- first-level United States subdivisions are recognized in place names
  because USGS writes US places as ``"<place>, CA"`` or ``"<place>, Alaska"``.
  A US outlying area with its own ISO 3166-1 code (Puerto Rico, Guam...)
  resolves to that code.
"""

import gettext
import re
import unicodedata
from dataclasses import dataclass
from enum import StrEnum
from functools import cache
from types import MappingProxyType
from typing import Final

import pycountry

# Common English short names that ISO 3166-1 does not list, mapped to ISO alpha-2.
COMMON_NAME_ALIASES: Final = MappingProxyType(
    {
        "Britain": "GB",
        "Brunei": "BN",
        "Burma": "MM",
        "Cape Verde": "CV",
        "East Timor": "TL",
        "Great Britain": "GB",
        "Ivory Coast": "CI",
        "Macedonia": "MK",
        "Russia": "RU",
        "Swaziland": "SZ",
        "The Bahamas": "BS",
        "The Gambia": "GM",
        "Turkey": "TR",
        "Vatican": "VA",
        "Vatican City": "VA",
    }
)


# Languages whose country names are matched in text that is in that language (ADR-0039).
TRANSLATED_NAME_LANGUAGES: Final = ("es", "fr", "de", "pt", "it", "id")

# Common short names the iso-codes translations do not list, per language.
COMMON_NAME_ALIASES_BY_LANGUAGE: Final = MappingProxyType(
    {
        "es": MappingProxyType({"Rusia": "RU", "Gran Bretaña": "GB", "Birmania": "MM"}),
        "fr": MappingProxyType({"Grande-Bretagne": "GB", "Birmanie": "MM"}),
        "de": MappingProxyType(
            {"Russland": "RU", "Großbritannien": "GB", "Weißrussland": "BY", "Birma": "MM"}
        ),
        "pt": MappingProxyType({"Rússia": "RU", "Irã": "IR", "Grã-Bretanha": "GB"}),
        "it": MappingProxyType({"Gran Bretagna": "GB", "Birmania": "MM"}),
        "id": MappingProxyType({"Rusia": "RU", "Tiongkok": "CN", "Inggris": "GB"}),
    }
)


class CountryMatchKind(StrEnum):
    ALPHA2 = "alpha2"
    ALPHA3 = "alpha3"
    NUMERIC = "numeric"
    NAME = "name"  # an ISO name, official name or common name
    ALIAS = "alias"  # COMMON_NAME_ALIASES
    TRANSLATED_NAME = "translated_name"  # a name in TRANSLATED_NAME_LANGUAGES
    US_SUBDIVISION = "us_subdivision"  # a US state or territory (USGS place names)


@dataclass(frozen=True, slots=True)
class CountryMatch:
    """An identifier resolved to an ISO 3166-1 country."""

    alpha2: str
    kind: CountryMatchKind
    matched: str  # the matched name, as a name_key() for text matches
    start: int | None = None  # where countries_in_text found it in the input
    end: int | None = None


@dataclass(frozen=True, slots=True)
class IsoCountry:
    alpha2: str
    alpha3: str
    numeric: str
    name: str


_TWO_LETTERS: Final = re.compile(r"^[A-Za-z]{2}$")
_THREE_LETTERS: Final = re.compile(r"^[A-Za-z]{3}$")
_THREE_DIGITS: Final = re.compile(r"^[0-9]{3}$")
_NON_ALNUM: Final = re.compile(r"[^0-9a-z]+")
MAX_INPUT_LENGTH: Final = 20_000


def name_key(value: str) -> str:
    """A comparison key: accents removed, casefolded, punctuation as single spaces."""
    decomposed = unicodedata.normalize("NFKD", value[:MAX_INPUT_LENGTH])
    stripped = "".join(c for c in decomposed if not unicodedata.combining(c))
    return _NON_ALNUM.sub(" ", stripped.casefold().replace("&", " and ")).strip()


def iso_countries() -> tuple[IsoCountry, ...]:
    """Every ISO 3166-1 country, ordered by alpha-2 code."""
    return tuple(
        sorted(
            (IsoCountry(c.alpha_2, c.alpha_3, c.numeric, c.name) for c in pycountry.countries),
            key=lambda country: country.alpha2,
        )
    )


def country_name(alpha2: str) -> str | None:
    country = _by_alpha2().get(alpha2.upper())
    return country.name if country else None


def normalize_country(value: str) -> CountryMatch | None:
    """Resolve an ISO code (alpha-2, alpha-3 or numeric) or an English name to ISO alpha-2.

    Returns None when the value is unknown or ambiguous. Never guesses.
    """
    text = value.strip()
    if not text or len(text) > 200:
        return None
    if _TWO_LETTERS.match(text):
        country = _by_alpha2().get(text.upper())
        return CountryMatch(country.alpha2, CountryMatchKind.ALPHA2, text) if country else None
    if _THREE_LETTERS.match(text):
        alpha2 = _alpha2_by_alpha3().get(text.upper())
        if alpha2 is not None:
            return CountryMatch(alpha2, CountryMatchKind.ALPHA3, text)
        # Not an alpha-3 code: it may still be a short name, checked below.
    if _THREE_DIGITS.match(text):
        alpha2 = _alpha2_by_numeric().get(text)
        return CountryMatch(alpha2, CountryMatchKind.NUMERIC, text) if alpha2 else None
    found = _names().get(name_key(text))
    if found is None:
        return None
    alpha2, kind = found
    return CountryMatch(alpha2, kind, text)


def resolve_place_country(place: str) -> CountryMatch | None:
    """The country a free-text place name is in, when the name says so unambiguously.

    Tried in order, on the last comma-separated part, then on the whole text:
    a two-letter code (a US state's postal code first, as USGS writes them, then
    ISO alpha-2), a country name, a US state name, and finally the only country
    or US state named anywhere in the place. None when nothing or more than one
    country matches.
    """
    text = place.strip()[:MAX_INPUT_LENGTH]
    parts = [part.strip() for part in text.split(",") if part.strip()]
    if not parts:
        return None
    last = parts[-1]
    if re.fullmatch(r"[A-Z]{2}", last):
        us = _us_subdivisions_by_postal().get(last)
        if us is not None:
            return CountryMatch(us, CountryMatchKind.US_SUBDIVISION, last)
        country = _by_alpha2().get(last)
        return CountryMatch(country.alpha2, CountryMatchKind.ALPHA2, last) if country else None
    if len(parts) > 1 or not _THREE_LETTERS.match(last):
        named = _names().get(name_key(last))
        if named is not None:
            return CountryMatch(named[0], named[1], last)
        us_name = _us_subdivisions_by_name().get(name_key(last))
        if us_name is not None:
            return CountryMatch(us_name, CountryMatchKind.US_SUBDIVISION, last)
    mentions = countries_in_text(text)
    if len({mention.alpha2 for mention in mentions}) == 1:
        return mentions[0]
    return None


def countries_in_text(text: str, *, language: str | None = None) -> list[CountryMatch]:
    """Countries named in free text, in order of appearance (whole words only).

    English names are always matched. When ``language`` is one of
    ``TRANSLATED_NAME_LANGUAGES``, that language's names are matched too and win
    where a name means different countries in the two languages.

    Codes are not looked for in text (``IN`` and ``US`` are words). The longest
    name wins where names overlap, so "Papua New Guinea" is not also "Guinea"
    and "New Jersey" (a US state) is not Jersey. Words that are also country
    names ("Chad", "Jordan", "Turkey") are matched: text mentions are weak
    evidence and are recorded as such, never used to place an event.
    """
    if not text.strip():
        return []
    pattern, table = _text_matcher(language if language in TRANSLATED_NAME_LANGUAGES else None)
    folded, positions = _fold(text[:MAX_INPUT_LENGTH])
    return [
        CountryMatch(
            table[match.group(1)][0],
            table[match.group(1)][1],
            match.group(1),
            positions[match.start(1)],
            positions[match.end(1) - 1] + 1,
        )
        for match in pattern.finditer(folded)
    ]


def _fold(text: str) -> tuple[str, list[int]]:
    """``name_key(text)`` without the final strip, and each character's index in ``text``."""
    out: list[str] = []
    positions: list[int] = []
    for index, char in enumerate(text):
        decomposed = unicodedata.normalize("NFKD", char)
        base = "".join(c for c in decomposed if not unicodedata.combining(c))
        piece = base.casefold().replace("&", " and ")
        for folded_char in piece:
            if not ("0" <= folded_char <= "9" or "a" <= folded_char <= "z"):
                folded_char = " "
                if out and out[-1] == " ":
                    continue
            out.append(folded_char)
            positions.append(index)
    return "".join(out), positions


# --- lookup tables, built once from pycountry ------------------------------------


@cache
def _by_alpha2() -> dict[str, IsoCountry]:
    return {country.alpha2: country for country in iso_countries()}


@cache
def _alpha2_by_alpha3() -> dict[str, str]:
    return {country.alpha3: country.alpha2 for country in iso_countries()}


@cache
def _alpha2_by_numeric() -> dict[str, str]:
    return {country.numeric: country.alpha2 for country in iso_countries()}


def _name_variants(name: str) -> list[tuple[str, int]]:
    """``name`` and its re-ordered forms, each with a priority (lower wins).

    "Korea, Republic of" -> "Korea, Republic of" (0), "Republic of Korea" (1),
    "Korea" (2). A leading "The" is dropped from re-ordered forms.
    """
    variants = [(name, 0)]
    if ", " in name:
        head, _, tail = name.partition(", ")
        reordered = f"{tail} {head}"
        if reordered.casefold().startswith("the "):
            reordered = reordered[4:]
        variants += [(reordered, 1), (head, 2)]
    return variants


@cache
def _names() -> dict[str, tuple[str, CountryMatchKind]]:
    """Name key -> (alpha-2, kind). Keys that mean more than one country are left out."""
    candidates: dict[str, dict[int, set[tuple[str, CountryMatchKind]]]] = {}

    def add(key_source: str, alpha2: str, priority: int, kind: CountryMatchKind) -> None:
        key = name_key(key_source)
        if key:
            candidates.setdefault(key, {}).setdefault(priority, set()).add((alpha2, kind))

    for country in pycountry.countries:
        for attribute in ("name", "official_name", "common_name"):
            value = getattr(country, attribute, None)
            if isinstance(value, str):
                for variant, priority in _name_variants(value):
                    add(variant, country.alpha_2, priority, CountryMatchKind.NAME)
    for alias, alpha2 in COMMON_NAME_ALIASES.items():
        add(alias, alpha2, 0, CountryMatchKind.ALIAS)

    names: dict[str, tuple[str, CountryMatchKind]] = {}
    for key, by_priority in candidates.items():
        best = by_priority[min(by_priority)]
        if len({alpha2 for alpha2, _ in best}) == 1:
            names[key] = min(best)
    return names


@dataclass(frozen=True, slots=True)
class _UsSubdivision:
    postal: str  # "CA" for US-CA
    name: str
    country: str  # its own ISO 3166-1 code for outlying areas (PR, GU...), else US


@cache
def _us_subdivisions() -> tuple[_UsSubdivision, ...]:
    # pycountry's lookup methods are untyped.
    found = pycountry.subdivisions.get(country_code="US") or []  # type: ignore[no-untyped-call]
    result: list[_UsSubdivision] = []
    for sub in found:
        postal = str(sub.code).removeprefix("US-")
        outlying = sub.type == "Outlying area" and postal in _by_alpha2() and postal != "US"
        result.append(_UsSubdivision(postal, str(sub.name), postal if outlying else "US"))
    return tuple(sorted(result, key=lambda sub: sub.postal))


@cache
def _us_subdivisions_by_postal() -> dict[str, str]:
    return {sub.postal: sub.country for sub in _us_subdivisions()}


@cache
def _us_subdivisions_by_name() -> dict[str, str]:
    """US state and territory names, minus any that are also a country name (Georgia)."""
    names = _names()
    return {
        key: sub.country
        for sub in _us_subdivisions()
        if (key := name_key(sub.name)) and key not in names
    }


@cache
def _translated_names(language: str) -> dict[str, tuple[str, CountryMatchKind]]:
    """Name key -> (alpha-2, kind) in ``language``. Ambiguous keys are left out."""
    translation = gettext.translation("iso3166-1", pycountry.LOCALES_DIR, languages=[language])
    candidates: dict[str, dict[int, set[str]]] = {}

    def add(name: str, alpha2: str, priority: int) -> None:
        if key := name_key(name):
            candidates.setdefault(key, {}).setdefault(priority, set()).add(alpha2)

    for country in pycountry.countries:
        for attribute in ("name", "official_name", "common_name"):
            value = getattr(country, attribute, None)
            if isinstance(value, str):
                for variant, priority in _name_variants(translation.gettext(value)):
                    add(variant, country.alpha_2, priority)
    for alias, alpha2 in COMMON_NAME_ALIASES_BY_LANGUAGE.get(language, {}).items():
        add(alias, alpha2, 0)
    names: dict[str, tuple[str, CountryMatchKind]] = {}
    for key, by_priority in candidates.items():
        best = by_priority[min(by_priority)]
        if len(best) == 1:
            names[key] = (next(iter(best)), CountryMatchKind.TRANSLATED_NAME)
    return names


@cache
def _text_matcher(
    language: str | None = None,
) -> tuple[re.Pattern[str], dict[str, tuple[str, CountryMatchKind]]]:
    table = dict(_names())
    if language is not None:
        table.update(_translated_names(language))
    for key, alpha2 in _us_subdivisions_by_name().items():
        table.setdefault(key, (alpha2, CountryMatchKind.US_SUBDIVISION))
    alternatives = "|".join(re.escape(key) for key in sorted(table, key=len, reverse=True))
    return re.compile(rf"(?<![0-9a-z])({alternatives})(?![0-9a-z])"), table


__all__ = [
    "COMMON_NAME_ALIASES",
    "COMMON_NAME_ALIASES_BY_LANGUAGE",
    "TRANSLATED_NAME_LANGUAGES",
    "CountryMatch",
    "CountryMatchKind",
    "IsoCountry",
    "countries_in_text",
    "country_name",
    "iso_countries",
    "name_key",
    "normalize_country",
    "resolve_place_country",
]
