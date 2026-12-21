"""Country names in the selected additional languages (ADR-0039). Synthetic sentences."""

import pytest

from worldnexus.modules.geo import (
    TRANSLATED_NAME_LANGUAGES,
    CountryMatchKind,
    countries_in_text,
    name_key,
)
from worldnexus.modules.geo.iso3166 import COMMON_NAME_ALIASES_BY_LANGUAGE, normalize_country


@pytest.mark.parametrize(
    ("language", "text", "expected"),
    [
        ("es", "Alemania y Estados Unidos firmaron un acuerdo con México.", ["DE", "US", "MX"]),
        ("fr", "L'Allemagne et le Royaume-Uni ont parlé avec la Chine.", ["DE", "GB", "CN"]),
        ("de", "Russland und die Türkei verhandeln über Syrien.", ["RU", "TR", "SY"]),
        ("pt", "O Irã e a Rússia assinaram um acordo com o Brasil.", ["IR", "RU", "BR"]),
        ("it", "La Germania e la Cina hanno parlato con il Messico.", ["DE", "CN", "MX"]),
        ("id", "Tiongkok dan Amerika Serikat bertemu di Jerman.", ["CN", "US", "DE"]),
    ],
)
def test_names_in_the_text_language_are_found(
    language: str, text: str, expected: list[str]
) -> None:
    found = countries_in_text(text, language=language)
    assert [m.alpha2 for m in found] == expected
    for match in found:
        # Spans point into the text as written, accents and case included.
        assert match.start is not None and match.end is not None
        assert match.matched == name_key(text[match.start : match.end])


def test_translated_names_need_the_language() -> None:
    text = "Alemania firmó con Estados Unidos."
    assert [m.alpha2 for m in countries_in_text(text)] == []
    found = countries_in_text(text, language="es")
    assert {m.kind for m in found} == {CountryMatchKind.TRANSLATED_NAME}


def test_english_names_still_match_in_other_languages() -> None:
    found = countries_in_text("Le Chili et le Japan", language="fr")
    assert [m.alpha2 for m in found] == ["CL", "JP"]


def test_unsupported_language_matches_english_only() -> None:
    assert [m.alpha2 for m in countries_in_text("Germany, Alemania", language="xx")] == ["DE"]


def test_spans_survive_accents_and_case() -> None:
    text = "Inondations au VIÊT NAM et en Côte d'Ivoire"
    found = countries_in_text(text, language="fr")
    assert [(m.alpha2, text[m.start or 0 : m.end]) for m in found] == [
        ("VN", "VIÊT NAM"),
        ("CI", "Côte d'Ivoire"),
    ]


def test_aliases_point_at_iso_codes() -> None:
    assert set(COMMON_NAME_ALIASES_BY_LANGUAGE) <= set(TRANSLATED_NAME_LANGUAGES)
    for aliases in COMMON_NAME_ALIASES_BY_LANGUAGE.values():
        for code in aliases.values():
            assert normalize_country(code) is not None
