"""Stage 4, event classification: which taxonomy category the record's content belongs to.

When the record produced an event, the provider's category is authoritative
(``method=source``) and the interpretation only cross-checks it (agreement is
recorded). Otherwise the interpretation stage's category decides
(``method=model`` when a model's answer was verified, ``method=rule`` for the
keyword rules), and a weak, tied or model-flagged result is marked uncertain;
no evidence gives no category, never a guess.

Enabled plugin classifiers (ADR-0038) then run on the same text. Their
suggestions are recorded every time, checked against the taxonomy, and only
ever fill an empty classification (``method=plugin``, marked uncertain, with
confidence capped below the built-in rules); they never override the
provider, the rules or a verified model answer.
"""

from collections.abc import Callable, Sequence
from decimal import Decimal
from typing import ClassVar, Final

from pydantic import Field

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
from worldnexus.modules.events import TAXONOMY, CategoryCode, EventDigest
from worldnexus.plugins import ClassifierOutcome, GuardedClassifier, get_plugin_host

SOURCE_CONFIDENCE = Decimal("0.9500")
# A plugin suggestion below this confidence is recorded but never applied.
PLUGIN_MIN_CONFIDENCE: Final = 0.5
# An applied plugin suggestion is stored with at most this confidence.
PLUGIN_CONFIDENCE_CAP: Final = Decimal("0.6000")


class PluginSuggestion(StageOutput):
    """One plugin classifier's answer for this text, as reviewed by the host."""

    plugin: str
    plugin_version: str
    classifier: str
    classifier_version: str
    category: str | None = None
    subcategory: str | None = None
    confidence: Decimal | None = None
    rationale: str | None = None
    valid: bool = False
    problem: str | None = None


class ClassificationOutput(StageOutput):
    category: str | None
    subcategory: str | None
    confidence: Decimal
    uncertain: bool
    method: str  # source | rule | model | plugin | none
    classifier_version: str
    rationale: str
    matched_terms: list[str]
    rule_category: str | None
    rule_subcategory: str | None
    agrees_with_source: bool | None
    plugin_suggestions: list[PluginSuggestion] = Field(default_factory=list)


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


def review_plugin_outcome(outcome: ClassifierOutcome) -> PluginSuggestion:
    """Pure: a classifier outcome checked against the taxonomy."""
    base = PluginSuggestion(
        plugin=outcome.plugin_id,
        plugin_version=outcome.plugin_version,
        classifier=outcome.classifier,
        classifier_version=outcome.classifier_version,
    )
    if outcome.error is not None:
        return base.model_copy(update={"problem": outcome.error})
    found = outcome.suggestion
    if found is None:
        return base
    values = {
        "category": found.category,
        "subcategory": found.subcategory,
        "confidence": Decimal(str(found.confidence)).quantize(Decimal("0.0001")),
        "rationale": found.rationale,
    }
    try:
        code = CategoryCode(found.category)
    except ValueError:
        return base.model_copy(update={**values, "problem": "category not in the taxonomy"})
    if found.subcategory is not None and found.subcategory not in TAXONOMY[code].subcategories:
        return base.model_copy(update={**values, "problem": "subcategory not in the category"})
    return base.model_copy(update={**values, "valid": True})


def apply_plugin_suggestions(
    output: ClassificationOutput, suggestions: Sequence[PluginSuggestion]
) -> ClassificationOutput:
    """Pure: record the suggestions; fill an empty classification with the strongest one."""
    recorded = output.model_copy(update={"plugin_suggestions": list(suggestions)})
    if output.category is not None:
        return recorded
    usable = [
        s
        for s in suggestions
        if s.valid
        and s.confidence is not None
        and s.confidence >= Decimal(str(PLUGIN_MIN_CONFIDENCE))
    ]
    if not usable:
        return recorded
    # Strongest first; ties go to the earlier plugin and classifier (stable order).
    best = max(usable, key=lambda s: s.confidence or Decimal(0))
    confidence = best.confidence or Decimal(0)
    return recorded.model_copy(
        update={
            "category": best.category,
            "subcategory": best.subcategory,
            "confidence": min(confidence, PLUGIN_CONFIDENCE_CAP),
            "uncertain": True,
            "method": "plugin",
            "classifier_version": (
                f"plugin:{best.plugin}@{best.plugin_version}/{best.classifier}@{best.classifier_version}"
            )[:100],
            "rationale": f"plugin {best.plugin} suggests: {best.rationale}"[:500],
        }
    )


def _plugin_classifiers() -> tuple[GuardedClassifier, ...]:
    return get_plugin_host().classifiers()


def _matched(found: Extraction) -> list[str]:
    """The cue words behind a rule classification (from its rationale), else none."""
    if found.method != "rule" or ": " not in found.category_rationale:
        return []
    cues = found.category_rationale.split(": ", 1)[1].split(";", 1)[0]
    return [c.strip() for c in cues.split(",") if c.strip()]


class ClassificationStage:
    name: ClassVar[str] = "classification"
    version: ClassVar[str] = "k3"
    output_model: ClassVar[type[StageOutput]] = ClassificationOutput

    def __init__(
        self, classifiers: Callable[[], Sequence[GuardedClassifier]] = _plugin_classifiers
    ) -> None:
        self._classifiers = classifiers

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
        suggestions = [
            review_plugin_outcome(guard.classify(normalized.text)) for guard in self._classifiers()
        ]
        if suggestions:
            output = apply_plugin_suggestions(output, suggestions)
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
                "plugin_suggestions": [
                    s.model_dump(mode="json") for s in output.plugin_suggestions
                ],
            },
        )
        label = output.category or "unclassified"
        return StageResult(
            "succeeded", output, f"{label} ({output.method}, confidence {output.confidence})"
        )


__all__ = [
    "ClassificationOutput",
    "ClassificationStage",
    "PluginSuggestion",
    "apply_plugin_suggestions",
    "classify_content",
    "review_plugin_outcome",
]
