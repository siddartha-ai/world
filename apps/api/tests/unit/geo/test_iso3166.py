"""ISO 3166 normalization and place/text country resolution (no database, no network).

Place strings follow the formats the connectors receive (USGS ComCat places,
GDELT ActionGeo_FullName); they are parser inputs, not events.
"""

import pycountry
import pytest

from worldnexus.modules.geo import CountryMatchKind, countries_in_text, normalize_country
from worldnexus.modules.geo.iso3166 import (
    COMMON_NAME_ALIASES,
    iso_countries,
    resolve_place_country,
)


@pytest.mark.parametrize(
    ("value", "alpha2", "kind"),
    [
        ("UA", "UA", CountryMatchKind.ALPHA2),
        ("ua", "UA", CountryMatchKind.ALPHA2),
        ("UKR", "UA", CountryMatchKind.ALPHA3),
        ("804", "UA", CountryMatchKind.NUMERIC),
        ("Ukraine", "UA", CountryMatchKind.NAME),
        ("  ukraine ", "UA", CountryMatchKind.NAME),
        ("Côte d'Ivoire", "CI", CountryMatchKind.NAME),
        ("Cote d Ivoire", "CI", CountryMatchKind.NAME),
        ("Korea, Republic of", "KR", CountryMatchKind.NAME),
        ("Republic of Korea", "KR", CountryMatchKind.NAME),
        ("South Korea", "KR", CountryMatchKind.NAME),
        ("Democratic Republic of the Congo", "CD", CountryMatchKind.NAME),
        ("Congo", "CG", CountryMatchKind.NAME),
        ("Russia", "RU", CountryMatchKind.ALIAS),
        ("UNITED STATES", "US", CountryMatchKind.NAME),
    ],
)
def test_normalizes_iso_codes_and_names(value: str, alpha2: str, kind: CountryMatchKind) -> None:
    match = normalize_country(value)
    assert match is not None
    assert (match.alpha2, match.kind) == (alpha2, kind)


@pytest.mark.parametrize(
    "value",
    [
        "",
        "Korea",  # North or South: ambiguous, never guessed
        "Virgin Islands",  # British or US
        "XK",  # not an ISO 3166-1 code
        "XA",  # user-assigned range
        "AFR",  # a CAMEO region code, not a country
        "999",
        "Fixtureland",
    ],
)
def test_unknown_or_ambiguous_identifiers_are_not_resolved(value: str) -> None:
    assert normalize_country(value) is None


def test_two_letter_input_is_only_ever_iso_alpha2() -> None:
    # FIPS 10-4 "AU" is Austria; as an ISO code it is Australia, and only ISO is read.
    match = normalize_country("AU")
    assert match is not None and match.alpha2 == "AU"
    assert match.kind is CountryMatchKind.ALPHA2


def test_country_list_is_iso_3166_1() -> None:
    countries = iso_countries()
    assert len(countries) == len(pycountry.countries)
    assert len({c.alpha2 for c in countries}) == len(countries)


def test_every_alias_targets_an_iso_country_and_is_needed() -> None:
    codes = {country.alpha2 for country in iso_countries()}
    assert set(COMMON_NAME_ALIASES.values()) <= codes
    for alias, alpha2 in COMMON_NAME_ALIASES.items():
        match = normalize_country(alias)
        assert match is not None and match.alpha2 == alpha2
        assert match.kind is CountryMatchKind.ALIAS, f"{alias} is already an ISO name"


@pytest.mark.parametrize(
    ("place", "alpha2", "kind"),
    [
        ("10 km SSW of Ridgecrest, CA", "US", CountryMatchKind.US_SUBDIVISION),
        ("45 km S of Kodiak, Alaska", "US", CountryMatchKind.US_SUBDIVISION),
        ("5 km W of Guadalupe Victoria, B.C., MX", "MX", CountryMatchKind.ALPHA2),
        ("12 km N of Ponce, Puerto Rico", "PR", CountryMatchKind.NAME),
        ("3 km E of Yigo Village, GU", "GU", CountryMatchKind.US_SUBDIVISION),
        ("Kyiv, Kyyiv, Misto, Ukraine", "UA", CountryMatchKind.NAME),
        ("Tbilisi, Georgia", "GE", CountryMatchKind.NAME),
        ("south of the Fiji Islands", "FJ", CountryMatchKind.NAME),
        ("Papua New Guinea", "PG", CountryMatchKind.NAME),
    ],
)
def test_resolves_the_country_of_a_place_name(
    place: str, alpha2: str, kind: CountryMatchKind
) -> None:
    match = resolve_place_country(place)
    assert match is not None
    assert (match.alpha2, match.kind) == (alpha2, kind)


@pytest.mark.parametrize(
    "place", ["Mid-Atlantic Ridge", "Fixtureville", "", "border of Chile and Argentina"]
)
def test_places_without_one_clear_country_are_not_resolved(place: str) -> None:
    assert resolve_place_country(place) is None


def test_text_mentions_prefer_the_longest_name() -> None:
    found = countries_in_text("FIXTURE: talks in New Jersey about Papua New Guinea and Niger")
    assert [(m.alpha2, m.kind) for m in found] == [
        ("US", CountryMatchKind.US_SUBDIVISION),
        ("PG", CountryMatchKind.NAME),
        ("NE", CountryMatchKind.NAME),
    ]


def test_text_search_ignores_codes_and_partial_words() -> None:
    assert countries_in_text("IN US terms, Nigerian and Omani are adjectives") == []
