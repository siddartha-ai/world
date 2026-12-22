"""Stage 5, entity extraction: countries, places, organizations, companies, people,
industries and dates named in the record's content.

Stores the interpretation stage's entities: verified model mentions
(``method=model``) or the deterministic rules in ``entity_rules.py``
(``method=rule``); names the source itself supplied (enrichment's
organizations and persons, the event's place name) are added as
``method=source``. Every mention is stored with its span in the
normalized text, or without a span when the source supplied it but the text
does not contain it.
"""

from decimal import Decimal
from typing import ClassVar

from worldnexus.modules.analysis.assisted import ExtractedMention, Extraction, extract_by_rules
from worldnexus.modules.analysis.repository import ContentRepository
from worldnexus.modules.analysis.stages.base import (
    StageContext,
    StageOutput,
    StageResult,
    StageSkipped,
)
from worldnexus.modules.analysis.stages.interpretation import InterpretationOutput, source_names
from worldnexus.modules.analysis.stages.normalization import NormalizationOutput
from worldnexus.modules.events import EventDigest

MAX_ENTITIES = 200


class EntityOut(StageOutput):
    entity_type: str
    text: str
    normalized: str
    start: int | None
    end: int | None
    confidence: Decimal
    uncertain: bool
    method: str
    attributes: dict[str, object]


class EntitiesOutput(StageOutput):
    extractor_version: str
    entities: list[EntityOut]


def _out(mention: ExtractedMention) -> EntityOut:
    return EntityOut(
        entity_type=mention.entity_type,
        text=mention.text[:500],
        normalized=mention.normalized[:500],
        start=mention.start,
        end=mention.end,
        confidence=mention.confidence,
        uncertain=mention.uncertain,
        method=mention.method,
        attributes=mention.attributes,
    )


def find_entities(
    text: str,
    events: tuple[EventDigest, ...],
    extraction: Extraction | None = None,
    *,
    language: str | None = None,
) -> EntitiesOutput:
    """Pure: entities in ``text`` and those supplied with the record's events.

    ``extraction`` is the interpretation stage's result; without it the rules run here.
    """
    if extraction is None:
        organizations, persons, places = source_names(events)
        extraction = extract_by_rules(
            text,
            source_organizations=organizations,
            source_persons=persons,
            source_places=places,
            language=language,
        )
    version = (
        f"{extraction.model_name}+{extraction.prompt_version}"
        if extraction.method == "model"
        else extraction.rules_version
    )
    return EntitiesOutput(
        extractor_version=version[:100],
        entities=[_out(m) for m in extraction.entities[:MAX_ENTITIES]],
    )


class EntityStage:
    name: ClassVar[str] = "entities"
    version: ClassVar[str] = "t2"
    output_model: ClassVar[type[StageOutput]] = EntitiesOutput

    async def run(self, context: StageContext) -> StageResult:
        normalized = context.output("normalization", NormalizationOutput)
        if normalized is None or normalized.content_id is None:
            return StageResult("skipped", StageSkipped(reason="no normalized text"), "no text")
        interpreted = context.output("interpretation", InterpretationOutput)
        output = find_entities(
            normalized.text,
            context.events,
            interpreted.extraction if interpreted is not None else None,
            language=normalized.language,
        )
        await ContentRepository(context.session).replace_entities(
            normalized.content_id,
            [
                {
                    "entity_type": e.entity_type,
                    "surface_text": e.text,
                    "normalized": e.normalized,
                    "char_start": e.start,
                    "char_end": e.end,
                    "confidence": e.confidence,
                    "uncertain": e.uncertain,
                    "method": e.method,
                    "extractor_version": output.extractor_version,
                    "attributes": e.attributes,
                }
                for e in output.entities
            ],
        )
        counts: dict[str, int] = {}
        for entity in output.entities:
            counts[entity.entity_type] = counts.get(entity.entity_type, 0) + 1
        summary = ", ".join(f"{n} {t}" for t, n in sorted(counts.items())) or "no entities"
        return StageResult("succeeded", output, summary)


__all__ = ["EntitiesOutput", "EntityOut", "EntityStage", "find_entities"]
