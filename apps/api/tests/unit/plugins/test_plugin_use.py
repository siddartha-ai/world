"""How plugin contributions are used: classification, the API, the testing kit (ADR-0038).

FIXTURE plugins only; no real source or data.
"""

from decimal import Decimal
from typing import Any

import pytest

from tests.conftest import api_client
from tests.unit.plugins.test_plugin_host import Echo, load, manifest, suggestion
from worldnexus.core.settings import Settings
from worldnexus.main import create_app
from worldnexus.modules.analysis.stages.classification import (
    ClassificationOutput,
    apply_plugin_suggestions,
    classify_content,
    review_plugin_outcome,
)
from worldnexus.plugins import (
    ClassifierOutcome,
    Contributions,
    LayerSpec,
    Permission,
    Plugin,
    PluginHost,
    get_plugin_host,
)
from worldnexus.plugins.testing import assert_plugin_valid, classify, plugin_problems


def outcome(**overrides: Any) -> ClassifierOutcome:
    values: dict[str, Any] = {
        "plugin_id": "fixture-plugin",
        "plugin_version": "1.0.0",
        "classifier": "echo",
        "classifier_version": "1",
        "suggestion": suggestion(),
    }
    values.update(overrides)
    return ClassifierOutcome(**values)


EMPTY = classify_content("FIXTURE: the committee adjourned.", ())


def test_empty_rule_classification_is_the_starting_point() -> None:
    assert EMPTY.category is None
    assert EMPTY.method == "none"


# -- classification -------------------------------------------------------------


def test_review_checks_the_taxonomy() -> None:
    assert review_plugin_outcome(outcome()).valid
    bad_category = review_plugin_outcome(outcome(suggestion=suggestion(category="volcanoes")))
    assert not bad_category.valid and bad_category.problem == "category not in the taxonomy"
    bad_sub = review_plugin_outcome(outcome(suggestion=suggestion(subcategory="hurricane")))
    assert not bad_sub.valid and bad_sub.problem == "subcategory not in the category"
    failed = review_plugin_outcome(outcome(suggestion=None, error="raised KeyError"))
    assert not failed.valid and failed.problem == "raised KeyError"
    nothing = review_plugin_outcome(outcome(suggestion=None))
    assert not nothing.valid and nothing.problem is None and nothing.category is None


def test_a_plugin_fills_an_empty_classification_uncertain_and_capped() -> None:
    result = apply_plugin_suggestions(EMPTY, [review_plugin_outcome(outcome())])
    assert result.category == "natural-disaster"
    assert result.subcategory == "flood"
    assert result.method == "plugin"
    assert result.uncertain
    assert result.confidence == Decimal("0.6000")
    assert result.classifier_version == "plugin:fixture-plugin@1.0.0/echo@1"
    assert result.rationale.startswith("plugin fixture-plugin suggests:")
    assert len(result.plugin_suggestions) == 1


def test_plugins_never_override_an_existing_classification() -> None:
    ruled: ClassificationOutput = classify_content(
        "FIXTURE: a magnitude 6 earthquake struck the region.", ()
    )
    assert ruled.category is not None
    result = apply_plugin_suggestions(
        ruled,
        [
            review_plugin_outcome(
                outcome(suggestion=suggestion(category="weather", subcategory=None))
            )
        ],
    )
    assert (result.category, result.method) == (ruled.category, ruled.method)
    assert result.plugin_suggestions[0].category == "weather"


def test_weak_or_invalid_suggestions_are_recorded_but_not_applied() -> None:
    weak = review_plugin_outcome(outcome(suggestion=suggestion(confidence=0.49)))
    invalid = review_plugin_outcome(outcome(suggestion=suggestion(category="nope")))
    result = apply_plugin_suggestions(EMPTY, [weak, invalid])
    assert result.category is None
    assert result.method == "none"
    assert len(result.plugin_suggestions) == 2


def test_the_strongest_valid_suggestion_wins() -> None:
    low = review_plugin_outcome(outcome(classifier="a", suggestion=suggestion(confidence=0.55)))
    high = review_plugin_outcome(
        outcome(classifier="b", suggestion=suggestion(subcategory="wildfire", confidence=0.9))
    )
    assert apply_plugin_suggestions(EMPTY, [low, high]).subcategory == "wildfire"


# -- API --------------------------------------------------------------------------


LAYER = LayerSpec(
    id="severe-hazards",
    title="Severe hazards",
    description="FIXTURE layer",
    categories=("natural-disaster",),
    severities=("severe", "extreme"),
)
BAD_LAYER = LayerSpec(id="bad", title="Bad", description="FIXTURE", categories=("volcanoes",))


def fixture_host() -> PluginHost:
    plugin = Plugin(
        manifest(permissions={Permission.CLASSIFY_TEXT, Permission.DEFINE_LAYERS}),
        contribute=lambda _settings: Contributions(
            classifiers=(Echo(),), layers=(LAYER, BAD_LAYER)
        ),
    )
    broken = Plugin(manifest(id="fixture-broken", api_version="9.0"))
    return load(
        ("fixture-plugin", plugin),
        ("fixture-broken", broken),
        ("fixture-off", object()),
        enabled=["fixture-plugin", "fixture-broken"],
    )


@pytest.mark.anyio
async def test_plugins_endpoint_lists_states_without_secrets(offline_settings: Settings) -> None:
    app = create_app(offline_settings)
    app.dependency_overrides[get_plugin_host] = fixture_host
    async with api_client(app) as client:
        response = await client.get("/api/v1/plugins")
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["plugin_api_version"] == "1.1"
    by_id = {p["id"]: p for p in data["plugins"]}
    assert by_id["fixture-plugin"]["state"] == "active"
    assert by_id["fixture-plugin"]["classifiers"] == ["echo"]
    assert by_id["fixture-plugin"]["permissions"] == ["classify_text", "define_layers"]
    assert by_id["fixture-broken"]["state"] == "failed"
    assert by_id["fixture-broken"]["reason"].startswith("built for plugin API 9.0")
    assert by_id["fixture-off"] == {**by_id["fixture-off"], "state": "disabled", "name": None}


@pytest.mark.anyio
async def test_layers_endpoint_serves_only_valid_layers(offline_settings: Settings) -> None:
    app = create_app(offline_settings)
    app.dependency_overrides[get_plugin_host] = fixture_host
    async with api_client(app) as client:
        response = await client.get("/api/v1/plugins/layers")
    assert response.status_code == 200
    assert response.json()["data"] == [
        {
            "plugin": "fixture-plugin",
            "id": "fixture-plugin/severe-hazards",
            "title": "Severe hazards",
            "description": "FIXTURE layer",
            "categories": ["natural-disaster"],
            "severities": ["severe", "extreme"],
        }
    ]


# -- testing kit --------------------------------------------------------------------


def test_testing_kit_reports_problems_and_runs_classifiers() -> None:
    good = Plugin(
        manifest(permissions={Permission.CLASSIFY_TEXT}),
        contribute=lambda _settings: Contributions(classifiers=(Echo(answer=suggestion()),)),
    )
    assert_plugin_valid(good)
    assert classify(good, "anything") == suggestion()

    wrong = Plugin(
        manifest(permissions={Permission.CLASSIFY_TEXT, Permission.DEFINE_LAYERS}),
        contribute=lambda _settings: Contributions(
            classifiers=(Echo(answer=suggestion(category="nope")),), layers=(BAD_LAYER,)
        ),
    )
    problems = plugin_problems(wrong)
    assert "layer bad names unknown categories: volcanoes" in problems
    assert "classifier echo suggested unknown category 'nope'" in problems
    with pytest.raises(AssertionError, match="plugin problems"):
        assert_plugin_valid(wrong)

    raising = Plugin(
        manifest(permissions={Permission.CLASSIFY_TEXT}),
        contribute=lambda _settings: Contributions(classifiers=(Echo(error=KeyError("k")),)),
    )
    assert plugin_problems(raising) == ["classifier echo: raised KeyError on a sample text"]
    assert plugin_problems(Plugin(manifest(api_version="3.0")))[0].startswith("not loaded:")
