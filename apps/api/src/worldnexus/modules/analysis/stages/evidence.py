"""Stage 7, evidence storage: the record's text as citable passages with provenance.

Each field's normalized text is split into sentence-aligned passages of at
most ``MAX_PASSAGE_CHARS``, with offsets into the normalized text. A passage
carries its source, link, publication and fetch times, event, category and
countries, so the analyst can retrieve and cite it without reading other
modules' tables, and a ``search_vector`` for full-text search. Passages that
read like instructions to a model are flagged ``instruction_like``.
"""

from typing import ClassVar

from worldnexus.modules.analysis.repository import PassageRepository
from worldnexus.modules.analysis.stages.base import (
    StageContext,
    StageOutput,
    StageResult,
    StageSkipped,
)
from worldnexus.modules.analysis.stages.classification import ClassificationOutput
from worldnexus.modules.analysis.stages.entities import EntitiesOutput
from worldnexus.modules.analysis.stages.normalization import NormalizationOutput
from worldnexus.modules.analysis.text import passages, safety_flags

MAX_PASSAGES = 200


class PassageOut(StageOutput):
    field: str
    index: int
    start: int
    end: int
    text: str
    flags: list[str]


class EvidenceOutput(StageOutput):
    passages: list[PassageOut]
    event_id: str | None
    country_codes: list[str]
    flagged: int


def build_passages(normalized: NormalizationOutput) -> list[PassageOut]:
    """Pure: sentence-aligned passages of each field's text, in order."""
    result: list[PassageOut] = []
    for segment in normalized.segments:
        chunk = normalized.text[segment.start : segment.end]
        for span in passages(chunk, offset=segment.start):
            if len(result) >= MAX_PASSAGES:
                return result
            result.append(
                PassageOut(
                    field=segment.field,
                    index=len(result),
                    start=span.start,
                    end=span.end,
                    text=span.text,
                    flags=safety_flags(span.text),
                )
            )
    return result


class EvidenceStage:
    name: ClassVar[str] = "evidence"
    version: ClassVar[str] = "v1"
    output_model: ClassVar[type[StageOutput]] = EvidenceOutput

    async def run(self, context: StageContext) -> StageResult:
        normalized = context.output("normalization", NormalizationOutput)
        if normalized is None or normalized.content_id is None:
            return StageResult("skipped", StageSkipped(reason="no normalized text"), "no text")
        classification = context.output("classification", ClassificationOutput)
        entities = context.output("entities", EntitiesOutput)
        built = build_passages(normalized)
        event = next((e for e in context.events if e.status != "retracted"), None)
        countries = sorted(
            {*(event.country_codes if event else ())}
            | {
                str(e.attributes["iso_alpha2"])
                for e in (entities.entities if entities else [])
                if e.entity_type == "country" and not e.uncertain and "iso_alpha2" in e.attributes
            }
        )
        record = context.record
        await PassageRepository(context.session).replace_for_content(
            normalized.content_id,
            [
                {
                    "source_record_id": record.id,
                    "event_id": event.id if event else None,
                    "source_slug": record.source_slug,
                    "source_name": record.source_name,
                    "source_url": record.source_url,
                    "published_at": record.published_at,
                    "fetched_at": record.fetched_at,
                    "occurred_at": event.occurred_at if event else record.published_at,
                    "category": classification.category if classification else None,
                    "country_codes": countries,
                    "field": p.field,
                    "passage_index": p.index,
                    "char_start": p.start,
                    "char_end": p.end,
                    "passage": p.text,
                    "flags": p.flags,
                }
                for p in built
            ],
        )
        flagged = sum(1 for p in built if p.flags)
        output = EvidenceOutput(
            passages=built,
            event_id=str(event.id) if event else None,
            country_codes=countries,
            flagged=flagged,
        )
        return StageResult(
            "succeeded",
            output,
            f"{len(built)} passage(s)"
            + (f", {flagged} flagged instruction-like" if flagged else ""),
        )


__all__ = ["EvidenceOutput", "EvidenceStage", "PassageOut", "build_passages"]
