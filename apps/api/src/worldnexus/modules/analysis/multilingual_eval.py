"""Measure multilingual quality against a labelled evaluation set (ADR-0039).

Reports, for the synthetic set in ``tests/fixtures/multilingual_eval``:

- language identification: accuracy, per-language accuracy, how often it
  abstained (``und`` for a labelled language) and how often it named the
  wrong language (the error that matters: abstaining is safe, a wrong tag is not);
- country extraction: precision, recall and F1 of ``geo.countries_in_text``
  with the identified language, beside the English-only baseline, so the gain
  from the translated names is visible;
- translation, only when a model is given: chrF against the reference
  translations and how many translations passed the reference-free checks.
  Without a model the translation metrics are reported as not measured.

Pure apart from awaiting the translator.
"""

import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict

from worldnexus.modules.analysis.language import identify_language
from worldnexus.modules.analysis.translation import Translation, chrf
from worldnexus.modules.geo import countries_in_text


class MultilingualCase(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    language: str  # expected BCP 47 tag, "und" when no language can be seen
    countries: list[str]
    text: str
    reference_en: str | None
    tags: list[str] = []


class MultilingualSet(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str
    description: str
    cases: list[MultilingualCase]


def load_multilingual_set(path: Path) -> MultilingualSet:
    return MultilingualSet.model_validate_json(path.read_text(encoding="utf-8"))


Translator = Callable[[str, str], Awaitable[Translation]]  # (text, language) -> translation


@dataclass
class _Counts:
    tp: int = 0
    fp: int = 0
    fn: int = 0

    def add(self, found: set[str], expected: set[str]) -> None:
        self.tp += len(found & expected)
        self.fp += len(found - expected)
        self.fn += len(expected - found)

    def scores(self) -> dict[str, float | int | None]:
        precision = self.tp / (self.tp + self.fp) if self.tp + self.fp else None
        recall = self.tp / (self.tp + self.fn) if self.tp + self.fn else None
        f1 = (
            2 * precision * recall / (precision + recall)
            if precision is not None and recall is not None and precision + recall
            else None
        )
        return {
            "tp": self.tp,
            "fp": self.fp,
            "fn": self.fn,
            "precision": _round(precision),
            "recall": _round(recall),
            "f1": _round(f1),
        }


def _round(value: float | None) -> float | None:
    return None if value is None else round(value, 3)


@dataclass
class MultilingualReport:
    name: str
    cases: int = 0
    language_correct: int = 0
    language_abstained: int = 0
    language_wrong: int = 0
    by_language: dict[str, list[int]] = field(default_factory=dict)  # tag -> [correct, total]
    countries: _Counts = field(default_factory=_Counts)
    countries_english_only: _Counts = field(default_factory=_Counts)
    translator: str | None = None
    translations: int = 0
    translations_passed: int = 0
    chrf_scores: list[float] = field(default_factory=list)
    errors: list[dict[str, Any]] = field(default_factory=list)  # Any: JSON

    def as_dict(self, *, with_errors: bool = True) -> dict[str, Any]:  # Any: JSON
        translation: dict[str, Any]  # Any: JSON
        if self.translator is None:
            translation = {"measured": False, "reason": "no language model configured"}
        else:
            translation = {
                "measured": True,
                "translator": self.translator,
                "translated": self.translations,
                "passed_checks": self.translations_passed,
                "chrf_mean": _round(sum(self.chrf_scores) / len(self.chrf_scores))
                if self.chrf_scores
                else None,
            }
        out: dict[str, Any] = {  # Any: JSON
            "name": self.name,
            "cases": self.cases,
            "language_identification": {
                "accuracy": _round(self.language_correct / self.cases) if self.cases else None,
                "abstained": self.language_abstained,
                "wrong_language": self.language_wrong,
                "by_language": {
                    tag: {"correct": c, "cases": t}
                    for tag, (c, t) in sorted(self.by_language.items())
                },
            },
            "countries": self.countries.scores(),
            "countries_english_names_only": self.countries_english_only.scores(),
            "translation": translation,
        }
        if with_errors:
            out["errors"] = self.errors
        return out


def score_language(report: MultilingualReport, case: MultilingualCase) -> str:
    """Score the identified language; returns the tag used for country matching."""
    guess = identify_language(case.text)
    expected_und = case.language == "und"
    counts = report.by_language.setdefault(case.language, [0, 0])
    counts[1] += 1
    if (expected_und and not guess.determined) or guess.tag == case.language:
        report.language_correct += 1
        counts[0] += 1
    elif not guess.determined:
        report.language_abstained += 1
        report.errors.append({"case": case.id, "language": guess.tag, "expected": case.language})
    else:
        report.language_wrong += 1
        report.errors.append({"case": case.id, "language": guess.tag, "expected": case.language})
    return guess.tag


async def evaluate_multilingual(
    eval_set: MultilingualSet,
    *,
    name: str,
    translator: Translator | None = None,
    translator_name: str | None = None,
) -> MultilingualReport:
    report = MultilingualReport(name=name, translator=translator_name if translator else None)
    for case in eval_set.cases:
        report.cases += 1
        tag = score_language(report, case)
        expected = set(case.countries)
        found = {m.alpha2 for m in countries_in_text(case.text, language=tag)}
        report.countries.add(found, expected)
        report.countries_english_only.add(
            {m.alpha2 for m in countries_in_text(case.text)}, expected
        )
        if found != expected:
            report.errors.append(
                {"case": case.id, "countries": sorted(found), "expected": sorted(expected)}
            )
        if translator is not None and case.reference_en is not None:
            translation = await translator(case.text, tag)
            report.translations += 1
            report.translations_passed += int(translation.checks.passed)
            report.chrf_scores.append(chrf(translation.text, case.reference_en))
    return report


def multilingual_report_json(report: MultilingualReport, *, with_errors: bool = True) -> str:
    return json.dumps(report.as_dict(with_errors=with_errors), indent=2, ensure_ascii=False)


__all__ = [
    "MultilingualCase",
    "MultilingualReport",
    "MultilingualSet",
    "evaluate_multilingual",
    "load_multilingual_set",
    "multilingual_report_json",
]
