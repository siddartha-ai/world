"""Stage 11, event correlation: cross-category relationships (ADR-0028).

Runs the rules in ``correlation.py`` for each event of the record against
candidate events (see ``correlation_service.py``), stores what qualifies with
its label, confidence, evidence and explanation, and switches off stored
correlations of these events that no longer qualify. Unlike the relationship
stage's links (same incident, shared actor, co-located), a correlation joins
events of different kinds: a hazard and the infrastructure near it, a supply
disruption and a market report on the same commodity, a vulnerability and the
software it touches, a trade restriction and the industry it names.
"""

from typing import ClassVar

from worldnexus.modules.analysis.correlation import CORRELATION_VERSION
from worldnexus.modules.analysis.correlation_service import correlate_events
from worldnexus.modules.analysis.stages.base import (
    StageContext,
    StageOutput,
    StageResult,
    StageSkipped,
)


class CorrelationOut(StageOutput):
    from_event_id: str
    to_event_id: str
    relation_type: str
    label: str
    confidence: str


class CorrelationOutput(StageOutput):
    rule_version: str
    correlations: list[CorrelationOut]


class CorrelationStage:
    name: ClassVar[str] = "correlation"
    version: ClassVar[str] = CORRELATION_VERSION
    output_model: ClassVar[type[StageOutput]] = CorrelationOutput

    async def run(self, context: StageContext) -> StageResult:
        if not context.events:
            return StageResult(
                "skipped", StageSkipped(reason="the record produced no event"), "no event"
            )
        found = await correlate_events(
            context.session, context.events, now=context.now, job_id=context.job_id
        )
        counts: dict[str, int] = {}
        for correlation in found:
            counts[correlation.label.value] = counts.get(correlation.label.value, 0) + 1
        summary = ", ".join(f"{n} {t}" for t, n in sorted(counts.items())) or "no correlations"
        return StageResult(
            "succeeded",
            CorrelationOutput(
                rule_version=CORRELATION_VERSION,
                correlations=[
                    CorrelationOut(
                        from_event_id=str(c.from_event_id),
                        to_event_id=str(c.to_event_id),
                        relation_type=c.relation_type.value,
                        label=c.label.value,
                        confidence=str(c.confidence),
                    )
                    for c in found
                ],
            ),
            summary,
        )


__all__ = ["CorrelationOutput", "CorrelationStage"]
