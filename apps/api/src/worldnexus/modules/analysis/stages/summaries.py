"""Stage 8, intelligence summaries: a short, cited summary of each event the record feeds.

By default the summary is built by a template from stored facts only (title,
category, time, place, how many reports and sources), ``producer=rule``. Each
sentence is stored as a claim citing the source records it came from, so the
summary is checkable. When ``ANALYSIS_LLM_SUMMARIES=true`` and a model is
configured, the model writes the summary from the event group's stored
passages (``grounding.py``); its answer is validated and every sentence must
cite passages it was given. Any model failure falls back to the template, and
the reason is recorded in the stage output.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from typing import ClassVar, Final

from pydantic import BaseModel, Field

from worldnexus.modules.analysis.grounding import (
    GROUNDING_RULES,
    CitationError,
    PromptPassage,
    check_citations,
    render_passages,
)
from worldnexus.modules.analysis.llm import (
    LLMError,
    LLMMessage,
    LLMProvider,
    LLMRequest,
    parse_json_output,
)
from worldnexus.modules.analysis.models import Producer
from worldnexus.modules.analysis.repository import PassageRepository, SummaryRepository
from worldnexus.modules.analysis.stages.base import (
    StageContext,
    StageOutput,
    StageResult,
    StageSkipped,
)
from worldnexus.modules.analysis.stages.deduplication import DeduplicationOutput
from worldnexus.modules.events import TAXONOMY, CategoryCode, EventDigest
from worldnexus.modules.geo import country_name

RULE_MODEL: Final = "worldnexus-rules"
TEMPLATE_VERSION: Final = "s1"
PROMPT_VERSION: Final = "summary-p1"
MAX_PROMPT_PASSAGES: Final = 20
LANGUAGE: Final = "en"


@dataclass(frozen=True, slots=True)
class SummarySentence:
    text: str
    record_ids: tuple[uuid.UUID, ...]
    excerpts: tuple[str | None, ...]


class SummaryOut(StageOutput):
    event_id: str
    summary_id: str | None
    producer: str
    model_name: str
    prompt_version: str
    text: str
    fallback_reason: str | None


class SummariesOutput(StageOutput):
    summaries: list[SummaryOut]


def _category_name(slug: str) -> str:
    try:
        return TAXONOMY[CategoryCode(slug)].name
    except ValueError:
        return slug


def template_summary(
    event: EventDigest, group_size: int, source_names: Sequence[str]
) -> list[SummarySentence]:
    """Pure: summary sentences built only from stored fields of ``event``."""
    records = event.source_record_ids
    when = event.occurred_at.strftime("%Y-%m-%d %H:%M UTC")
    where = event.place_name or ""
    countries = [country_name(c) or c for c in event.country_codes]
    category = _category_name(event.category)
    sub = f" ({event.subcategory.replace('-', ' ')})" if event.subcategory else ""
    sentences = [
        SummarySentence(
            f"{', '.join(source_names) or 'A source'} reported: \u201c{event.title}\u201d.",
            records,
            (event.title,) * len(records),
        ),
        SummarySentence(
            f"Classified as {category}{sub}, severity {event.severity_level},"
            f" occurring {when}" + (f" at {where}" if where else "") + ".",
            records,
            (None,) * len(records),
        ),
    ]
    if countries:
        sentences.append(
            SummarySentence(
                f"Countries named: {', '.join(countries[:8])}.", records, (None,) * len(records)
            )
        )
    if group_size > 1:
        sentences.append(
            SummarySentence(
                f"{group_size} reports are grouped as the same event (deterministic"
                " deduplication).",
                records,
                (None,) * len(records),
            )
        )
    if event.status == "retracted":
        sentences.append(
            SummarySentence(
                "The source has retracted this report.", records, (None,) * len(records)
            )
        )
    return sentences


class _ModelSentence(BaseModel):
    text: str = Field(min_length=1, max_length=500)
    citations: list[str] = Field(max_length=10)


class _ModelSummary(BaseModel):
    sentences: list[_ModelSentence] = Field(min_length=1, max_length=6)
    limitations: list[str] = Field(default_factory=list, max_length=5)


async def model_summary(
    llm: LLMProvider, event: EventDigest, passages: Sequence[tuple[PromptPassage, uuid.UUID]]
) -> list[SummarySentence]:
    """Ask the model for a cited summary; raises ``LLMError``/``CitationError`` if unusable."""
    shown = [p for p, _ in passages]
    by_id = {p.id: (p, record) for p, record in passages}
    request = LLMRequest(
        system=GROUNDING_RULES,
        purpose="event-summary",
        messages=(
            LLMMessage(
                "user",
                "Summarize the event these passages report, in at most 4 sentences, for an"
                " analyst. Answer only with JSON of the form"
                ' {"sentences": [{"text": "...", "citations": ["P1"]}], "limitations": ["..."]}.'
                f"\n\nEvent title (from the source): {event.title}\n\n" + render_passages(shown),
            ),
        ),
    )
    response = await llm.complete(request)
    answer = parse_json_output(response.text, _ModelSummary)
    check_citations([s.citations for s in answer.sentences], list(by_id))
    sentences: list[SummarySentence] = []
    for sentence in answer.sentences:
        cited = [by_id[c] for c in dict.fromkeys(sentence.citations)]
        sentences.append(
            SummarySentence(
                sentence.text.strip(),
                tuple(record for _, record in cited),
                tuple(p.text[:2000] for p, _ in cited),
            )
        )
    return sentences


class SummaryStage:
    name: ClassVar[str] = "summaries"
    version: ClassVar[str] = TEMPLATE_VERSION
    output_model: ClassVar[type[StageOutput]] = SummariesOutput

    async def run(self, context: StageContext) -> StageResult:
        if not context.events:
            return StageResult(
                "skipped", StageSkipped(reason="the record produced no event"), "no event"
            )
        dedup = context.output("deduplication", DeduplicationOutput)
        group_sizes = {
            e.event_id: e.cluster_report_count or 1 for e in (dedup.events if dedup else [])
        }
        members = {
            e.event_id: [uuid.UUID(p.event_id) for p in e.peers if p.same_cluster]
            for e in (dedup.events if dedup else [])
        }
        summaries = SummaryRepository(context.session)
        passages_repo = PassageRepository(context.session)
        use_model = context.settings.analysis_llm_summaries and context.llm is not None
        out: list[SummaryOut] = []
        for event in context.events:
            fallback: str | None = None
            sentences: list[SummarySentence] | None = None
            producer, model, version = Producer.RULE, RULE_MODEL, TEMPLATE_VERSION
            if use_model and context.llm is not None:
                rows = await passages_repo.current_for_events(
                    [event.id, *members.get(str(event.id), [])], limit=MAX_PROMPT_PASSAGES
                )
                prompt_passages = [
                    (
                        PromptPassage(
                            id=f"P{i + 1}",
                            source_name=row.source_name,
                            published_at=row.published_at,
                            fetched_at=row.fetched_at,
                            text=row.passage,
                            instruction_like="instruction_like" in row.flags,
                        ),
                        row.source_record_id,
                    )
                    for i, row in enumerate(rows)
                ]
                if not prompt_passages:
                    fallback = "no stored passages for the event"
                else:
                    try:
                        sentences = await model_summary(context.llm, event, prompt_passages)
                        producer, model, version = (
                            Producer.AI,
                            f"{context.llm.kind}:{context.llm.model}",
                            PROMPT_VERSION,
                        )
                    except (LLMError, CitationError) as exc:
                        fallback = str(exc)[:500]
            if sentences is None:
                sentences = template_summary(
                    event, group_sizes.get(str(event.id), 1), [context.record.source_name]
                )
            stored = await summaries.store(
                event_id=event.id,
                language=LANGUAGE,
                producer=producer,
                model_provider=context.llm.kind
                if producer is Producer.AI and context.llm
                else None,
                model_name=model,
                prompt_version=version,
                generated_at=context.now,
                sentences=[
                    (s.text, list(zip(s.record_ids, s.excerpts, strict=True))) for s in sentences
                ],
            )
            out.append(
                SummaryOut(
                    event_id=str(event.id),
                    summary_id=str(stored.id),
                    producer=producer.value,
                    model_name=model,
                    prompt_version=version,
                    text=stored.summary_text,
                    fallback_reason=fallback,
                )
            )
        producers = ", ".join(sorted({s.producer for s in out}))
        return StageResult(
            "succeeded", SummariesOutput(summaries=out), f"{len(out)} summary(ies) ({producers})"
        )


__all__ = ["SummariesOutput", "SummaryOut", "SummaryStage", "model_summary", "template_summary"]
