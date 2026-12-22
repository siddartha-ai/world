"""Language identification (analysis/language.py, ADR-0039). Synthetic sentences."""

from decimal import Decimal

import pytest

from worldnexus.modules.analysis.language import (
    FUNCTION_WORDS,
    SUPPORTED_LANGUAGES,
    identify_language,
)


@pytest.mark.parametrize(
    ("text", "tag"),
    [
        ("FIXTURE: The flood reached the town after heavy rain on Monday.", "en"),
        ("El terremoto sacudió la costa y dejó varios heridos, según las autoridades.", "es"),
        ("Le séisme a frappé la côte du pays selon les autorités.", "fr"),
        ("Das Erdbeben hat die Küste erschüttert, wie die Behörden mitteilten.", "de"),
        ("O terremoto atingiu a costa do país, segundo as autoridades.", "pt"),
        ("Il terremoto ha colpito la costa del paese secondo le autorità.", "it"),
        ("Gempa bumi yang mengguncang pantai itu telah merusak rumah, menurut polisi.", "id"),
        ("Землетрясение произошло у побережья, и это подтвердили власти.", "ru"),
        ("Президент заявил, что страна готова к переговорам", "ru"),
        ("Землетрус стався біля узбережжя, це підтвердила влада.", "uk"),
        ("해안에서 지진이 발생했다", "ko"),
        ("東京で地震が発生しました", "ja"),
        ("Σεισμός σημειώθηκε στην ακτή", "el"),
        ("רעידת אדמה התרחשה בחוף", "he"),
        ("ভূমিকম্পে উপকূল কেঁপে উঠেছে", "bn"),
    ],
)
def test_identifies_supported_languages_and_single_language_scripts(text: str, tag: str) -> None:
    guess = identify_language(text)
    assert guess.tag == tag
    assert guess.determined
    assert Decimal("0.5") <= guess.confidence < 1


@pytest.mark.parametrize(
    ("text", "tag"),
    [
        ("", "und"),
        ("12 34 !!", "und"),
        ("M 4.5 - Ridgecrest, CA", "und"),  # no function words: no language
        ("Santiago Valparaíso Chile", "und"),
        ("地震发生在海岸", "und-Hani"),  # Chinese or kanji-only Japanese
        ("الزلزال ضرب الساحل", "und-Arab"),  # Arabic, Persian, Urdu...
        ("भूकंप से तट हिल गया", "und-Deva"),  # Hindi, Marathi, Nepali...
        ("Землетрясение у побережья", "und-Cyrl"),  # no letter or word tells ru from uk
        # Regression: other Cyrillic languages were labelled Russian or Ukrainian.
        ("Правителството обяви, че ще увеличи помощта за България или Румъния", "und-Cyrl"),
        ("Міністр заявіў, што краіна гатовая да перамоў і супрацоўніцтва", "und-Cyrl"),
        ("Кыргызстандын президенти жаңы мыйзамга кол койду", "und-Cyrl"),
        ("Владата и опозицијата ќе разговараат за договор или избори", "und-Cyrl"),
        ("Монгол Улсын ерөнхийлөгч шинэ хуульд гарын үсэг зурав", "und-Cyrl"),
    ],
)
def test_never_guesses_without_signal(text: str, tag: str) -> None:
    guess = identify_language(text)
    assert guess.tag == tag
    assert not guess.determined
    assert guess.confidence == 0
    assert guess.method == "none"


def test_shared_function_words_decide_nothing_alone() -> None:
    # "de", "que" and "en" are Spanish, French and Portuguese words alike.
    assert identify_language("de que en de que en").tag == "und"


def test_supported_languages_are_english_plus_the_selected_ones() -> None:
    assert SUPPORTED_LANGUAGES == ("en", "es", "fr", "de", "pt", "it", "id")
    assert all(words == {w.casefold() for w in words} for words in FUNCTION_WORDS.values())


def test_identification_is_deterministic_and_bounded() -> None:
    text = "The report said the river was rising. " * 2_000
    assert identify_language(text) == identify_language(text)
    assert identify_language(text).tag == "en"
