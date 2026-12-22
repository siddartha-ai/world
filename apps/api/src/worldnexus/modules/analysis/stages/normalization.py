"""Stage 2, normalization: one clean text per record version, with where each field is.

Each extracted field is normalized (entities decoded, tags and control
characters removed, NFKC, spaces collapsed; words unchanged) and the fields are
joined with blank lines. ``segments`` say which characters came from which
field, so every later offset can be traced to the published field. The
extracted fields are stored verbatim beside the normalized text in
``analysis_record_content``: the original is never overwritten. The text's
language is identified from its script or function words (``language.py``,
ADR-0039); undetermined text is ``und``.
"""

from decimal import Decimal
from typing import ClassVar

from worldnexus.modules.analysis.language import identify_language
from worldnexus.modules.analysis.repository import ContentRepository
from worldnexus.modules.analysis.stages.base import (
    StageContext,
    StageOutput,
    StageResult,
    StageSkipped,
)
from worldnexus.modules.analysis.stages.extraction import ExtractionOutput
from worldnexus.modules.analysis.text import normalize_text, sha256_text

SEPARATOR = "\n\n"


class Segment(StageOutput):
    field: str
    start: int
    end: int


class NormalizationOutput(StageOutput):
    content_id: str | None = None  # set once stored
    text: str
    segments: list[Segment]
    language: str  # BCP 47: en, es, und, und-Cyrl (analysis/language.py)
    language_confidence: Decimal = Decimal("0")
    language_method: str = "none"
    normalized_hash: str
    dropped_fields: list[str]  # empty after normalization


def normalize_content(extraction: ExtractionOutput) -> NormalizationOutput:
    """Pure: the normalized text of the extracted fields, with field segments."""
    parts: list[str] = []
    segments: list[Segment] = []
    dropped: list[str] = []
    position = 0
    for field in extraction.fields:
        clean = normalize_text(field.text)
        if not clean:
            dropped.append(field.field)
            continue
        if parts:
            position += len(SEPARATOR)
        segments.append(Segment(field=field.field, start=position, end=position + len(clean)))
        parts.append(clean)
        position += len(clean)
    text = SEPARATOR.join(parts)
    language = identify_language(text)
    return NormalizationOutput(
        text=text,
        segments=segments,
        language=language.tag,
        language_confidence=language.confidence,
        language_method=language.method,
        normalized_hash=sha256_text(text),
        dropped_fields=dropped,
    )


class NormalizationStage:
    name: ClassVar[str] = "normalization"
    version: ClassVar[str] = "n3"
    output_model: ClassVar[type[StageOutput]] = NormalizationOutput

    async def run(self, context: StageContext) -> StageResult:
        extraction = context.output("extraction", ExtractionOutput)
        if extraction is None:
            return StageResult("skipped", StageSkipped(reason="nothing was extracted"), "no text")
        output = normalize_content(extraction)
        if not output.text:
            return StageResult(
                "skipped", StageSkipped(reason="no text left after normalization"), "no text"
            )
        content = await ContentRepository(context.session).store(
            job_id=context.job_id,
            source_record_id=context.record.id,
            content_hash=context.record.content_hash,
            original_fields=[f.model_dump() for f in extraction.fields],
            normalized_text=output.text,
            normalized_hash=output.normalized_hash,
            language=output.language,
        )
        stored = output.model_copy(update={"content_id": str(content.id)})
        return StageResult(
            "succeeded",
            stored,
            f"{len(output.text)} characters from {len(output.segments)} field(s),"
            f" language {output.language}",
        )


__all__ = ["NormalizationOutput", "NormalizationStage", "Segment", "normalize_content"]
