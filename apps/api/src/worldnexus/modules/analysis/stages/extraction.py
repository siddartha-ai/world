"""Stage 1, content extraction: the text fields of a source record, exactly as published.

Generic over sources: it walks the raw payload for string values under
well-known text keys (``title``, ``description``, ``place``...) plus the keys a
source declares in ``SOURCE_TEXT_KEYS``, and adds the title and description of
the events the record produced (the connector's deterministic rendering of the
payload, labelled ``event:<id>.title``). Values are kept verbatim; nothing is
cleaned here (that is normalization). URLs, codes and numbers are not text.
"""

from collections.abc import Iterator, Mapping, Sequence
from typing import Any, ClassVar, Final

from pydantic import Field

from worldnexus.modules.analysis.stages.base import (
    StageContext,
    StageOutput,
    StageResult,
    StageSkipped,
)
from worldnexus.modules.events import EventDigest
from worldnexus.modules.sources import RecordSnapshot

MAX_FIELDS: Final = 50
MAX_FIELD_CHARS: Final = 40_000
MAX_DEPTH: Final = 5
# Lower-cased payload keys whose string values are human-readable text.
TEXT_KEYS: Final = frozenset(
    {
        "title", "headline", "name", "description", "summary", "abstract", "body",
        "content", "text", "place", "place_name", "event", "message", "subject",
    }
)  # fmt: skip
# Extra keys per source slug (exact case), for sources whose text lives under other names.
SOURCE_TEXT_KEYS: Final[Mapping[str, frozenset[str]]] = {
    "gdelt-events": frozenset({"Actor1Name", "Actor2Name", "ActionGeo_FullName"}),
}


class ExtractedField(StageOutput):
    field: str = Field(max_length=200, description="Payload path or event field")
    text: str = Field(max_length=MAX_FIELD_CHARS)


class ExtractionOutput(StageOutput):
    fields: list[ExtractedField]
    source_url: str | None
    title: str | None  # the first title-like field, verbatim


def _walk(
    value: Any,  # Any: provider JSON
    path: str,
    depth: int,
    extra: frozenset[str],
) -> Iterator[tuple[str, str]]:
    if depth > MAX_DEPTH:
        return
    if isinstance(value, Mapping):
        for key in sorted(value, key=str):
            child = value[key]
            child_path = f"{path}.{key}" if path else str(key)
            if isinstance(child, str):
                if str(key).lower() in TEXT_KEYS or str(key) in extra:
                    yield child_path, child
            else:
                yield from _walk(child, child_path, depth + 1, extra)
    elif isinstance(value, list):
        for index, child in enumerate(value[:100]):
            yield from _walk(child, f"{path}[{index}]", depth + 1, extra)


def _is_text(value: str) -> bool:
    stripped = value.strip()
    if len(stripped) < 2 or stripped.startswith(("http://", "https://")):
        return False
    return any(c.isalpha() for c in stripped)


def extract_content(record: RecordSnapshot, events: Sequence[EventDigest]) -> ExtractionOutput:
    """The record's text fields, verbatim, payload first, then its events' text."""
    extra = SOURCE_TEXT_KEYS.get(record.source_slug, frozenset())
    found: list[ExtractedField] = []
    seen: set[str] = set()

    def add(field: str, text: str) -> None:
        if len(found) >= MAX_FIELDS or not _is_text(text):
            return
        key = text.strip()
        if key in seen:
            return
        seen.add(key)
        found.append(ExtractedField(field=field[:200], text=text[:MAX_FIELD_CHARS]))

    for path, text in _walk(record.payload, "", 0, extra):
        add(f"payload.{path}", text)
    for event in events:
        add(f"event:{event.id}.title", event.title)
        if event.description:
            add(f"event:{event.id}.description", event.description)
    title = next(
        (
            f.text
            for f in found
            if f.field.lower().endswith((".title", ".headline")) or f.field.endswith("].title")
        ),
        None,
    )
    return ExtractionOutput(fields=found, source_url=record.source_url, title=title)


class ExtractionStage:
    name: ClassVar[str] = "extraction"
    version: ClassVar[str] = "x1"
    output_model: ClassVar[type[StageOutput]] = ExtractionOutput

    async def run(self, context: StageContext) -> StageResult:
        output = extract_content(context.record, context.events)
        if not output.fields:
            return StageResult(
                "skipped", StageSkipped(reason="the record has no text fields"), "no text"
            )
        return StageResult("succeeded", output, f"{len(output.fields)} text field(s)")


__all__ = ["ExtractedField", "ExtractionOutput", "ExtractionStage", "extract_content"]
