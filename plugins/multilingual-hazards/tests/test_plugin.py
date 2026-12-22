"""Tests for the example plugin, using the WorldNexus plugin testing kit.

The sentences are SYNTHETIC (written for these tests); they report no real event.
"""

import pytest
from worldnexus.plugins import PluginState
from worldnexus.plugins.testing import assert_plugin_valid, classify, load_plugin

from worldnexus_plugin_multilingual_hazards import PLUGIN, TERMS, find_hazard_terms


def test_plugin_passes_the_servers_checks() -> None:
    assert_plugin_valid(PLUGIN)


@pytest.mark.parametrize(
    ("text", "subcategory"),
    [
        ("FIXTURE: Un fuerte terremoto sacudió la costa esta mañana.", "earthquake"),
        ("FIXTURE: Erupção vulcânica obriga a evacuação de aldeias.", "volcanic-eruption"),
        ("FIXTURE: Un glissement de terrain bloque la route nationale.", "landslide"),
        ("FIXTURE: Hochwasser und Überschwemmung im Flusstal.", "flood"),
        ("FIXTURE: Incendio boschivo vicino al paese.", "wildfire"),
        ("FIXTURE: Kebakaran hutan meluas di provinsi itu.", "wildfire"),
        ("FIXTURE: La SÉCHERESSE touche la région.", "drought"),
    ],
)
def test_hazard_words_suggest_a_subcategory(text: str, subcategory: str) -> None:
    found = classify(PLUGIN, text)
    assert found is not None
    assert (found.category, found.subcategory) == ("natural-disaster", subcategory)


def test_more_matches_mean_more_confidence() -> None:
    one = classify(PLUGIN, "FIXTURE: inundación en el valle")
    two = classify(PLUGIN, "FIXTURE: inundación e inundaciones en el valle")
    assert one is not None and two is not None
    assert one.confidence < two.confidence


def test_no_suggestion_without_a_hazard_or_when_two_tie() -> None:
    assert classify(PLUGIN, "FIXTURE: El consejo aprobó el presupuesto.") is None
    assert classify(PLUGIN, "FIXTURE: terremoto e inundación") is None


def test_words_inside_other_words_do_not_match() -> None:
    assert find_hazard_terms("FIXTURE: sismografía y fragancia") == {}


def test_min_matches_comes_from_the_plugins_own_variable() -> None:
    env = {"PLUGIN_MULTILINGUAL_HAZARDS_MIN_MATCHES": "2"}
    assert classify(PLUGIN, "FIXTURE: terremoto en la región", env=env) is None
    _host, status = load_plugin(PLUGIN, {"PLUGIN_MULTILINGUAL_HAZARDS_MIN_MATCHES": "0"})
    assert status.state is PluginState.FAILED
    assert status.reason is not None and "min_matches" in status.reason


def test_every_term_is_found_by_its_own_pattern() -> None:
    for subcategory, terms in TERMS.items():
        for term in terms:
            assert subcategory in find_hazard_terms(f"FIXTURE: {term}."), term
