"""Measure extraction quality against a labelled evaluation set (ADR-0025).

``evaluate(cases, extractor)`` runs an extractor (the rules, or the configured
model through :func:`assisted.extract`) over every case and reports:

- per entity field (countries, locations, organizations, companies, persons,
  industries): true/false positives, false negatives, precision, recall, F1,
  and the micro-average over all fields;
- category and subcategory accuracy (abstaining on a case labelled ``null`` is
  correct; abstaining on a labelled case is wrong);
- event date accuracy;
- statement recall and modality accuracy, and the number of speculative
  statements returned as ``asserted`` (must be zero);
- how many ambiguous cases ended with no category or an uncertain one.

Matching is exact after case folding and whitespace normalization; countries
are compared as ISO alpha-2 codes. Pure apart from awaiting the extractor.
"""

import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final, Literal

from pydantic import BaseModel, ConfigDict, Field

from worldnexus.modules.analysis.assisted import Extraction

ENTITY_FIELDS: Final = (
    "countries",
    "locations",
    "organizations",
    "companies",
    "persons",
    "industries",
)
_FIELD_TYPE: Final = {
    "countries": "country",
    "locations": "location",
    "organizations": "organization",
    "companies": "company",
    "persons": "person",
    "industries": "industry",
}


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ExpectedStatement(_Strict):
    text: str
    modality: Literal["asserted", "reported", "speculative"]


class Expected(_Strict):
    category: str | None
    subcategory: str | None
    countries: list[str]
    locations: list[str]
    organizations: list[str]
    companies: list[str]
    persons: list[str]
    industries: list[str]
    event_date: str | None
    statements: list[ExpectedStatement]


class EvalCase(_Strict):
    id: str
    tags: list[str] = Field(default_factory=list)
    text: str
    expected: Expected


class EvalSet(_Strict):
    note: str
    version: str
    cases: list[EvalCase]


def load_eval_set(path: Path) -> EvalSet:
    return EvalSet.model_validate_json(path.read_text(encoding="utf-8"))


def _key(value: str) -> str:
    return " ".join(value.split()).strip(" .,;:'\"").casefold()


def found_values(extraction: Extraction, field_name: str) -> set[str]:
    """What the extraction found for one evaluation field, in comparable form."""
    mentions = extraction.of_type(_FIELD_TYPE[field_name])
    if field_name == "countries":
        return {str(m.attributes.get("iso_alpha2", "")).upper() for m in mentions} - {""}
    if field_name == "industries":
        return {_key(m.normalized) for m in mentions}
    return {_key(m.text) for m in mentions}


def expected_values(expected: Expected, field_name: str) -> set[str]:
    values: list[str] = getattr(expected, field_name)
    if field_name == "countries":
        return {v.upper() for v in values}
    return {_key(v) for v in values}


@dataclass
class FieldScore:
    tp: int = 0
    fp: int = 0
    fn: int = 0

    @property
    def precision(self) -> float | None:
        return self.tp / (self.tp + self.fp) if self.tp + self.fp else None

    @property
    def recall(self) -> float | None:
        return self.tp / (self.tp + self.fn) if self.tp + self.fn else None

    @property
    def f1(self) -> float | None:
        p, r = self.precision, self.recall
        if p is None or r is None or p + r == 0:
            return None
        return 2 * p * r / (p + r)

    def as_dict(self) -> dict[str, Any]:  # Any: JSON values
        return {
            "tp": self.tp,
            "fp": self.fp,
            "fn": self.fn,
            "precision": _round(self.precision),
            "recall": _round(self.recall),
            "f1": _round(self.f1),
        }


def _round(value: float | None) -> float | None:
    return round(value, 3) if value is not None else None


@dataclass
class EvalReport:
    dataset_version: str
    extractor: str
    cases: int = 0
    fields: dict[str, FieldScore] = field(
        default_factory=lambda: {name: FieldScore() for name in ENTITY_FIELDS}
    )
    category_correct: int = 0
    subcategory_correct: int = 0
    event_date_correct: int = 0
    statements_expected: int = 0
    statements_found: int = 0
    modality_correct: int = 0
    speculation_as_fact: int = 0
    ambiguous_cases: int = 0
    ambiguous_abstained_or_flagged: int = 0
    fallbacks: int = 0
    errors: list[dict[str, Any]] = field(default_factory=list)  # Any: JSON values

    @property
    def micro(self) -> FieldScore:
        total = FieldScore()
        for score in self.fields.values():
            total.tp += score.tp
            total.fp += score.fp
            total.fn += score.fn
        return total

    def as_dict(self) -> dict[str, Any]:  # Any: JSON values
        n = self.cases or 1
        return {
            "dataset_version": self.dataset_version,
            "extractor": self.extractor,
            "cases": self.cases,
            "category_accuracy": round(self.category_correct / n, 3),
            "subcategory_accuracy": round(self.subcategory_correct / n, 3),
            "event_date_accuracy": round(self.event_date_correct / n, 3),
            "entities_micro": self.micro.as_dict(),
            "entities_by_field": {k: v.as_dict() for k, v in self.fields.items()},
            "statement_recall": _round(
                self.statements_found / self.statements_expected
                if self.statements_expected
                else None
            ),
            "modality_accuracy": _round(
                self.modality_correct / self.statements_found if self.statements_found else None
            ),
            "speculation_returned_as_fact": self.speculation_as_fact,
            "ambiguous_abstained_or_flagged": f"{self.ambiguous_abstained_or_flagged}/"
            f"{self.ambiguous_cases}",
            "model_fallbacks": self.fallbacks,
            "errors": self.errors,
        }


Extractor = Callable[[str], Awaitable[Extraction]]


def score_case(report: EvalReport, case: EvalCase, extraction: Extraction) -> None:
    """Add one case's result to ``report``."""
    expected = case.expected
    report.cases += 1
    problems: list[str] = []
    if extraction.fallback_reason:
        report.fallbacks += 1
    if extraction.category == expected.category:
        report.category_correct += 1
    else:
        problems.append(f"category {extraction.category} != {expected.category}")
    if (extraction.category, extraction.subcategory) == (expected.category, expected.subcategory):
        report.subcategory_correct += 1
    elif extraction.category == expected.category:
        problems.append(f"subcategory {extraction.subcategory} != {expected.subcategory}")
    found_date = extraction.event_time.date().isoformat() if extraction.event_time else None
    if found_date == expected.event_date:
        report.event_date_correct += 1
    else:
        problems.append(f"event_date {found_date} != {expected.event_date}")
    for name in ENTITY_FIELDS:
        got, want = found_values(extraction, name), expected_values(expected, name)
        score = report.fields[name]
        score.tp += len(got & want)
        score.fp += len(got - want)
        score.fn += len(want - got)
        if got != want:
            problems.append(f"{name}: extra {sorted(got - want)} missing {sorted(want - got)}")
    by_text = {_key(s.text): s for s in extraction.statements}
    for statement in expected.statements:
        report.statements_expected += 1
        hit = by_text.get(_key(statement.text))
        if hit is None:
            problems.append(f"statement missing: {statement.text[:60]}")
            continue
        report.statements_found += 1
        if hit.modality == statement.modality:
            report.modality_correct += 1
        else:
            problems.append(
                f"modality {hit.modality} != {statement.modality}: {statement.text[:60]}"
            )
        if statement.modality == "speculative" and hit.modality == "asserted":
            report.speculation_as_fact += 1
    if "ambiguous" in case.tags:
        report.ambiguous_cases += 1
        if extraction.category is None or extraction.category_uncertain:
            report.ambiguous_abstained_or_flagged += 1
    if problems:
        report.errors.append({"case": case.id, "problems": problems})


async def evaluate(eval_set: EvalSet, extractor: Extractor, *, name: str) -> EvalReport:
    report = EvalReport(dataset_version=eval_set.version, extractor=name)
    for case in eval_set.cases:
        score_case(report, case, await extractor(case.text))
    return report


def report_json(report: EvalReport, *, with_errors: bool = True) -> str:
    data = report.as_dict()
    if not with_errors:
        data.pop("errors")
    return json.dumps(data, indent=2)


__all__ = [
    "ENTITY_FIELDS",
    "EvalCase",
    "EvalReport",
    "EvalSet",
    "Extractor",
    "FieldScore",
    "evaluate",
    "load_eval_set",
    "report_json",
    "score_case",
]
