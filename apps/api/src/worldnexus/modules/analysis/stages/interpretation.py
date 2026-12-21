"""Stage 3, interpretation: AI-assisted (or rule-based) extraction of category,
entities, event time and key statements from the record's content (ADR-0025).

Uses the configured model only when ``ANALYSIS_LLM_EXTRACTION`` is true and a
provider is set; its answer is verified against the text before anything is
kept. Otherwise, or when the model fails, the deterministic rules decide and
the fallback reason is recorded. Writes ``analysis_extraction_run`` and
``analysis_statement``; the classification and entity stages store the
category and entities from this stage's output.
"""

import uuid
from typing import ClassVar

from worldnexus.modules.analysis.assisted import PROMPT_VERSION, RULES_VERSION, Extraction, extract
from worldnexus.modules.analysis.repository import ExtractionRepository
from worldnexus.modules.analysis.stages.base import (
    StageContext,
    StageOutput,
    StageResult,
    StageSkipped,
)
from worldnexus.modules.analysis.stages.normalization import NormalizationOutput
from worldnexus.modules.events import EventDigest


class InterpretationOutput(StageOutput):
    run_id: str
    extraction: Extraction


def source_names(
    events: tuple[EventDigest, ...],
) -> tuple[tuple[str, ...], tuple[str, ...], tuple[str, ...]]:
    """Organizations, persons and places the record's events were given by the source."""
    return (
        tuple(o for e in events for o in e.organizations),
        tuple(p for e in events for p in e.persons),
        tuple(e.place_name for e in events if e.place_name),
    )


class InterpretationStage:
    name: ClassVar[str] = "interpretation"
    version: ClassVar[str] = f"i1{RULES_VERSION}{PROMPT_VERSION.removeprefix('extract-')}"
    output_model: ClassVar[type[StageOutput]] = InterpretationOutput

    async def run(self, context: StageContext) -> StageResult:
        normalized = context.output("normalization", NormalizationOutput)
        if normalized is None or normalized.content_id is None:
            return StageResult("skipped", StageSkipped(reason="no normalized text"), "no text")
        organizations, persons, places = source_names(context.events)
        llm = context.llm if context.settings.analysis_llm_extraction else None
        extraction = await extract(
            normalized.text,
            llm=llm,
            source_organizations=organizations,
            source_persons=persons,
            source_places=places,
            language=normalized.language,
        )
        run_id = await ExtractionRepository(context.session).store(
            content_id=uuid.UUID(normalized.content_id),
            job_id=context.job_id,
            run={
                "method": extraction.method,
                "model_name": extraction.model_name,
                "prompt_version": extraction.prompt_version,
                "rules_version": extraction.rules_version,
                "event_time_text": extraction.event_time_text,
                "event_time": extraction.event_time,
                "event_time_precision": extraction.event_time_precision,
                "event_time_uncertain": extraction.event_time_uncertain,
                "uncertain_fields": extraction.uncertain_fields,
                "rejected": [r.model_dump() for r in extraction.rejected],
                "fallback_reason": extraction.fallback_reason,
                "input_tokens": extraction.input_tokens,
                "output_tokens": extraction.output_tokens,
            },
            statements=[
                {
                    "statement": s.text,
                    "char_start": s.start,
                    "char_end": s.end,
                    "modality": s.modality,
                    "attributed_to": s.attributed_to,
                    "method": s.method,
                    "cues": s.cues,
                    "modality_overridden": s.modality_overridden,
                }
                for s in extraction.statements
            ],
        )
        speculative = sum(s.modality == "speculative" for s in extraction.statements)
        summary = (
            f"{extraction.method}: {len(extraction.entities)} entities,"
            f" {len(extraction.statements)} statements ({speculative} speculative),"
            f" {len(extraction.rejected)} rejected"
        )
        if extraction.fallback_reason:
            summary += "; fell back to rules"
        return StageResult(
            "succeeded", InterpretationOutput(run_id=str(run_id), extraction=extraction), summary
        )


__all__ = ["InterpretationOutput", "InterpretationStage", "source_names"]
