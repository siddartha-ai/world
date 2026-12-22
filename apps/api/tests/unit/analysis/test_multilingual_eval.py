"""The multilingual evaluation set and its scorer (ADR-0039)."""

from pathlib import Path

import pytest

from worldnexus.analyze import main
from worldnexus.modules.analysis.multilingual_eval import (
    evaluate_multilingual,
    load_multilingual_set,
)
from worldnexus.modules.analysis.translation import Translation, check_translation

pytestmark = pytest.mark.anyio

EVAL_SET = Path(__file__).resolve().parents[2] / "fixtures/multilingual_eval/cases.json"


def test_the_set_is_synthetic_and_covers_every_supported_language() -> None:
    eval_set = load_multilingual_set(EVAL_SET)
    assert "SYNTHETIC" in eval_set.description
    assert all(case.text.startswith("FIXTURE:") for case in eval_set.cases)
    languages = {case.language for case in eval_set.cases}
    assert {"en", "es", "fr", "de", "pt", "it", "id", "und"} <= languages
    assert len({case.id for case in eval_set.cases}) == len(eval_set.cases)


async def test_rules_meet_the_documented_baseline() -> None:
    # The numbers in docs/architecture/multilingual.md; a change that lowers them
    # must say so there.
    report = (await evaluate_multilingual(load_multilingual_set(EVAL_SET), name="rule")).as_dict()
    language = report["language_identification"]
    assert language["wrong_language"] == 0  # abstaining is allowed, a wrong tag is not
    assert language["accuracy"] >= 0.95
    assert report["countries"]["precision"] == 1.0
    assert report["countries"]["recall"] >= 0.93
    # The translated names are what lifts recall above the English-only baseline.
    assert report["countries_english_names_only"]["recall"] < 0.5
    assert report["translation"] == {"measured": False, "reason": "no language model configured"}


async def test_translation_is_scored_against_the_references_when_a_translator_is_given() -> None:
    eval_set = load_multilingual_set(EVAL_SET)
    references = {case.text: case.reference_en for case in eval_set.cases}

    async def perfect(text: str, language: str) -> Translation:
        reference = references[text] or ""
        return Translation(
            language, language, "en", reference, "fixture", "translate-v1",
            check_translation(text, reference, latin_source=True), None, None,
        )  # fmt: skip

    report = await evaluate_multilingual(
        eval_set, name="fixture", translator=perfect, translator_name="fixture"
    )
    translation = report.as_dict()["translation"]
    assert translation["measured"]
    assert translation["chrf_mean"] == 100.0
    assert translation["translated"] == sum(1 for c in eval_set.cases if c.reference_en)


def test_cli_prints_the_report(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["evaluate-multilingual", "--no-errors"]) == 0
    assert '"wrong_language": 0' in capsys.readouterr().out
