"""Stage 4, event classification: which taxonomy category the record's content belongs to.

When the record produced an event, the provider's category is authoritative
(``method=source``) and the interpretation only cross-checks it (agreement is
recorded). Otherwise the interpretation stage's category decides
(``method=model`` when a model's answer was verified, ``method=rule`` for the
keyword rules), and a weak, tied or model-flagged result is marked uncertain;
no evidence gives no category, never a guess.
"""

from decimal import Decimal
from typing import ClassVar

from worldnexus.modules.analysis.assisted import Extraction, extract_by_rules
from worldnexus.modules.analysis.repository import ContentRepository
from worldnexus.modules.analysis.stages.base import (
    StageContext,
    StageOutput,
    StageResult,
    StageSkipped,
)
from worldnexus.modules.analysis.stages.interpretation import InterpretationOutput
from worldnexus.modules.analysis.stages.normalization import NormalizationOutput
from worldnexus.modules.events import EventDigest

SOURCE_CONFIDENCE = Decimal("0.9500")


class ClassificationOutput(StageOutput):
    category: str | None
    subcategory: str | None
    confidence: Decimal
    uncertain: bool
    method: str  # source | rule | none
    classifier_version: str
    rationale: str
    matched_terms: list[str]
    rule_category: str | None
    rule_subcategory: str | None
    agrees_with_source: bool | None


def _version(found: Extraction) -> str:
    if found.method == "model":
        return f"{found.model_name}+{found.prompt_version}"[:100]
    return found.rules_version


def classify_content(
    text: str, events: tuple[EventDigest, ...], extraction: Extraction | None = None
) -> ClassificationOutput:
    """Pure: the classification of ``text``, preferring the provider's category.

    ``extraction`` is the interpretation stage's result; without it the rules run here.
    """
    found = extraction if extraction is not None else extract_by_rules(text)
    event = events[0] if events else None
    if event is not None:
        agrees = found.category == event.category if found.category else None
        why = f"provider category {event.category}" + (
            f"/{event.subcategory}" if event.subcategory else ""
        )
        if agrees is not None:
            by = "rules" if found.method == "rule" else "model"
            why += f"; {by} agree" if agrees else f"; {by} suggest {found.category}"
        return ClassificationOutput(
            category=event.category,
            subcategory=event.subcategory,
            confidence=SOURCE_CONFIDENCE,
            uncertain=False,
            method="source",
            classifier_version=f"source+{_version(found)}"[:100],
            rationale=why,
            matched_terms=_matched(found),
            rule_category=found.category,
            rule_subcategory=found.subcategory,
            agrees_with_source=agrees,
        )
    return ClassificationOutput(
        category=found.category,
        subcategory=found.subcategory,
        confidence=found.category_confidence,
        uncertain=found.category_uncertain,
        method=found.method if found.category else "none",
        classifier_version=_version(found),
        rationale=found.category_rationale,
        matched_terms=_matched(found),
        rule_category=found.category,
        rule_subcategory=found.subcategory,
        agrees_with_source=None,
    )


def _matched(found: Extraction) -> list[str]:
    """The cue words behind a rule classification (from its rationale), else none."""
    if found.method != "rule" or ": " not in found.category_rationale:
        return []
    cues = found.category_rationale.split(": ", 1)[1].split(";", 1)[0]
    return [c.strip() for c in cues.split(",") if c.strip()]


class ClassificationStage:
    name: ClassVar[str] = "classification"
    version: ClassVar[str] = "k2"
    output_model: ClassVar[type[StageOutput]] = ClassificationOutput

    async def run(self, context: StageContext) -> StageResult:
        normalized = context.output("normalization", NormalizationOutput)
        if normalized is None or normalized.content_id is None:
            return StageResult("skipped", StageSkipped(reason="no normalized text"), "no text")
        interpreted = context.output("interpretation", InterpretationOutput)
        output = classify_content(
            normalized.text,
            context.events,
            interpreted.extraction if interpreted is not None else None,
        )
        await ContentRepository(context.session).store_classification(
            content_id=normalized.content_id,
            category=output.category,
            subcategory=output.subcategory,
            confidence=output.confidence,
            uncertain=output.uncertain,
            method=output.method,
            classifier_version=output.classifier_version,
            rationale=output.rationale,
            details={
                "matched_terms": output.matched_terms,
                "rule_category": output.rule_category,
                "rule_subcategory": output.rule_subcategory,
                "agrees_with_source": output.agrees_with_source,
            },
        )
        label = output.category or "unclassified"
        return StageResult(
            "succeeded", output, f"{label} ({output.method}, confidence {output.confidence})"
        )


__all__ = ["ClassificationOutput", "ClassificationStage", "classify_content"]
