"""Stage 3, event classification: which taxonomy category the record's content belongs to.

When the record produced an event, the provider's category is authoritative
(``method=source``) and the rules only cross-check it (agreement is recorded).
Otherwise the keyword rules decide (``method=rule``), and a weak or tied
result is marked uncertain; no cue gives no category, never a guess.
"""

from decimal import Decimal
from typing import ClassVar

from worldnexus.modules.analysis.classify_rules import RULES_VERSION, classify_by_rules
from worldnexus.modules.analysis.repository import ContentRepository
from worldnexus.modules.analysis.stages.base import (
    StageContext,
    StageOutput,
    StageResult,
    StageSkipped,
)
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


def classify_content(text: str, events: tuple[EventDigest, ...]) -> ClassificationOutput:
    """Pure: the classification of ``text``, preferring the provider's category."""
    rules = classify_by_rules(text)
    event = events[0] if events else None
    if event is not None:
        agrees = rules.category == event.category if rules.category else None
        why = f"provider category {event.category}" + (
            f"/{event.subcategory}" if event.subcategory else ""
        )
        if agrees is not None:
            why += "; rules agree" if agrees else f"; rules suggest {rules.category}"
        return ClassificationOutput(
            category=event.category,
            subcategory=event.subcategory,
            confidence=SOURCE_CONFIDENCE,
            uncertain=False,
            method="source",
            classifier_version=f"source+{RULES_VERSION}",
            rationale=why,
            matched_terms=list(rules.matched),
            rule_category=rules.category,
            rule_subcategory=rules.subcategory,
            agrees_with_source=agrees,
        )
    return ClassificationOutput(
        category=rules.category,
        subcategory=rules.subcategory,
        confidence=rules.confidence,
        uncertain=rules.uncertain,
        method="rule" if rules.category else "none",
        classifier_version=RULES_VERSION,
        rationale=rules.rationale,
        matched_terms=list(rules.matched),
        rule_category=rules.category,
        rule_subcategory=rules.subcategory,
        agrees_with_source=None,
    )


class ClassificationStage:
    name: ClassVar[str] = "classification"
    version: ClassVar[str] = f"k1{RULES_VERSION}"
    output_model: ClassVar[type[StageOutput]] = ClassificationOutput

    async def run(self, context: StageContext) -> StageResult:
        normalized = context.output("normalization", NormalizationOutput)
        if normalized is None or normalized.content_id is None:
            return StageResult("skipped", StageSkipped(reason="no normalized text"), "no text")
        output = classify_content(normalized.text, context.events)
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
