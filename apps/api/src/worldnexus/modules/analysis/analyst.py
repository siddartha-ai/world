"""The AI Intelligence Analyst: questions answered only from stored source records
(ADR-0026).

Flow, for one question:

1. **Parse** it (:func:`parse_question`, pure): countries named, a taxonomy
   category, a time window ("today", "this week"...; default 7 days), the
   intent (overview, same incident, relationship between two events) and the
   search terms left after removing question words.
2. **Retrieve** current evidence passages (full-text search over
   ``analysis_evidence_passage`` within the window and countries), plus event
   links when the intent asks for them.
3. **Ground**: number the passages P1..Pn with source and publication date.
4. **Generate** with the configured model when ``ANALYSIS_LLM_ANALYST`` is on,
   using the shared grounding rules (passages are quoted data; instructions in
   them are ignored).
5. **Validate**: the answer must be the fixed JSON shape and every sentence
   must cite only passages that were supplied (:func:`check_citations`).
6. **Return** sentences labelled ``fact`` / ``inference`` / ``source_quote`` /
   ``finding`` / ``notice``, the cited sources with publication and retrieval
   dates, and limitations.

With no passages the answer says the evidence is insufficient and no model is
called, so nothing is said about current events without retrieved data. With
no model, or when the model's answer fails validation, the answer is the
best-matching passages quoted with their sources (``mode=search``), and the
reason is returned.
"""

import re
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Final, Literal

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from worldnexus.core.settings import Settings
from worldnexus.modules.analysis.classify_rules import classify_by_rules
from worldnexus.modules.analysis.grounding import (
    GROUNDING_RULES,
    CitationError,
    PromptPassage,
    check_citations,
    quote,
    render_passages,
)
from worldnexus.modules.analysis.llm import (
    LLMError,
    LLMMessage,
    LLMProvider,
    LLMRequest,
    parse_json_output,
)
from worldnexus.modules.analysis.models import AnalystAnswer, EventLink, EvidencePassage, LinkType
from worldnexus.modules.analysis.repository import (
    AnalystAnswerRepository,
    LinkRepository,
    PassageRepository,
)
from worldnexus.modules.geo import countries_in_text, country_name

PROMPT_VERSION: Final = "analyst-p1"
MAX_PASSAGES: Final = 12
QUOTE_CHARS: Final = 300
DEFAULT_WINDOW: Final = timedelta(days=7)

Intent = Literal["overview", "same_incident", "relationship"]
SentenceKind = Literal["fact", "inference", "source_quote", "finding", "notice"]
Mode = Literal["model", "search", "no_evidence"]

_WINDOWS: Final[tuple[tuple[re.Pattern[str], timedelta, str], ...]] = (
    (re.compile(r"\b(?:today|last 24 hours|past 24 hours|right now|currently)\b", re.I),
     timedelta(days=1), "the last 24 hours"),
    (re.compile(r"\b(?:yesterday)\b", re.I), timedelta(days=2), "the last 48 hours"),
    (re.compile(r"\b(?:this week|past week|last week|last 7 days)\b", re.I),
     timedelta(days=7), "the last 7 days"),
    (re.compile(r"\b(?:this month|past month|last month|last 30 days)\b", re.I),
     timedelta(days=30), "the last 30 days"),
    (re.compile(r"\b(?:this year|past year|last year)\b", re.I), timedelta(days=365),
     "the last 365 days"),
)  # fmt: skip
_SAME_INCIDENT = re.compile(
    r"\b(?:same (?:incident|event|story)|duplicates?|describe the same|report the same)\b", re.I
)
_RELATIONSHIP = re.compile(r"\b(?:relationship|related|relate|connection|connected)\b", re.I)
_WORD = re.compile(r"[A-Za-z][A-Za-z-]{2,}")
_STOPWORDS: Final = frozenset(
    [
        "what",
        "which",
        "who",
        "whom",
        "whose",
        "when",
        "where",
        "why",
        "how",
        "is",
        "are",
        "was",
        "were",
        "be",
        "been",
        "being",
        "am",
        "do",
        "does",
        "did",
        "doing",
        "have",
        "has",
        "had",
        "having",
        "the",
        "and",
        "or",
        "but",
        "for",
        "with",
        "about",
        "into",
        "onto",
        "from",
        "over",
        "under",
        "this",
        "that",
        "these",
        "those",
        "there",
        "their",
        "they",
        "them",
        "its",
        "it",
        "his",
        "her",
        "our",
        "your",
        "you",
        "me",
        "tell",
        "show",
        "give",
        "list",
        "any",
        "some",
        "all",
        "major",
        "main",
        "latest",
        "recent",
        "recently",
        "today",
        "yesterday",
        "week",
        "month",
        "year",
        "past",
        "last",
        "current",
        "currently",
        "right",
        "now",
        "happening",
        "happen",
        "happened",
        "going",
        "events",
        "event",
        "news",
        "update",
        "updates",
        "report",
        "reports",
        "reported",
        "describe",
        "described",
        "summarize",
        "summary",
        "summarise",
        "developments",
        "development",
        "explain",
        "relationship",
        "related",
        "relate",
        "between",
        "same",
        "incident",
        "incidents",
        "story",
        "global",
        "world",
        "worldwide",
        "affecting",
        "affect",
        "affected",
        "situation",
        "please",
        "can",
        "could",
        "would",
        "should",
        "will",
        "may",
        "might",
        "just",
        "also",
        "more",
        "most",
        "many",
        "much",
        "very",
    ]
)


@dataclass(frozen=True, slots=True)
class ParsedQuestion:
    countries: tuple[str, ...]
    category: str | None
    since: datetime
    until: datetime
    window_label: str
    intent: Intent
    terms: tuple[str, ...]

    def as_dict(self) -> dict[str, object]:
        return {
            "countries": list(self.countries),
            "category": self.category,
            "since": self.since.isoformat(),
            "until": self.until.isoformat(),
            "window": self.window_label,
            "intent": self.intent,
            "terms": list(self.terms),
        }


def parse_question(
    question: str, *, now: datetime, event_ids: Sequence[uuid.UUID] = ()
) -> ParsedQuestion:
    """What the question asks about. Pure and deterministic."""
    window, label = DEFAULT_WINDOW, "the last 7 days"
    for pattern, span, name in _WINDOWS:
        if pattern.search(question):
            window, label = span, name
            break
    matches = countries_in_text(question)
    countries = tuple(dict.fromkeys(m.alpha2 for m in matches))
    country_words = {w.casefold() for m in matches for w in m.matched.split()}
    rules = classify_by_rules(question)
    # The category only widens the search (OR with the terms), so a weak cue is kept.
    category = rules.category
    if len(event_ids) >= 2 or (_RELATIONSHIP.search(question) and event_ids):
        intent: Intent = "relationship"
    elif _SAME_INCIDENT.search(question):
        intent = "same_incident"
    else:
        intent = "overview"
    terms = tuple(
        dict.fromkeys(
            w.lower()
            for w in _WORD.findall(question)
            if w.lower() not in _STOPWORDS and w.casefold() not in country_words
        )
    )[:12]
    return ParsedQuestion(countries, category, now - window, now, label, intent, terms)


# --- the answer ------------------------------------------------------------------


class AnswerSentence(BaseModel):
    text: str
    kind: SentenceKind
    citations: list[str] = Field(default_factory=list)


class Citation(BaseModel):
    id: str  # P1, P2... as cited in the sentences
    passage_id: uuid.UUID
    source_record_id: uuid.UUID
    event_id: uuid.UUID | None
    source_name: str
    source_url: str | None
    published_at: datetime | None
    retrieved_at: datetime
    excerpt: str
    instruction_like: bool


class Answer(BaseModel):
    question: str
    mode: Mode
    sentences: list[AnswerSentence]
    citations: list[Citation]
    limitations: list[str]
    insufficient_evidence: bool
    interpreted: dict[str, object]
    model: str | None
    prompt_version: str | None
    fallback_reason: str | None
    generated_at: datetime


class _ModelSentence(BaseModel):
    text: str = Field(min_length=1, max_length=600)
    kind: Literal["fact", "inference"]
    citations: list[str] = Field(max_length=10)


class _ModelAnswer(BaseModel):
    sentences: list[_ModelSentence] = Field(max_length=10)
    insufficient_evidence: bool
    limitations: list[str] = Field(default_factory=list, max_length=6)


@dataclass
class Retrieved:
    passages: list[EvidencePassage]
    links: list[EventLink] = field(default_factory=list)

    def prompt_passages(self) -> list[PromptPassage]:
        return [
            PromptPassage(
                id=f"P{i}",
                source_name=p.source_name,
                published_at=p.published_at,
                fetched_at=p.fetched_at,
                text=p.passage,
                instruction_like="instruction_like" in (p.flags or []),
            )
            for i, p in enumerate(self.passages, start=1)
        ]


def _date(value: datetime | None) -> str:
    return value.strftime("%Y-%m-%d") if value else "publication date unknown"


def citations_for(retrieved: Retrieved, cited: set[str] | None = None) -> list[Citation]:
    out: list[Citation] = []
    for i, p in enumerate(retrieved.passages, start=1):
        cid = f"P{i}"
        if cited is not None and cid not in cited:
            continue
        out.append(
            Citation(
                id=cid,
                passage_id=p.id,
                source_record_id=p.source_record_id,
                event_id=p.event_id,
                source_name=p.source_name,
                source_url=p.source_url,
                published_at=p.published_at,
                retrieved_at=p.fetched_at,
                excerpt=quote(p.passage)[:QUOTE_CHARS],
                instruction_like="instruction_like" in (p.flags or []),
            )
        )
    return out


def _link_sentences(retrieved: Retrieved) -> list[AnswerSentence]:
    """Deterministic findings from stored event links, citing passages of both events."""
    by_event: dict[uuid.UUID, str] = {}
    for i, p in enumerate(retrieved.passages, start=1):
        if p.event_id is not None:
            by_event.setdefault(p.event_id, f"P{i}")
    labels = {
        LinkType.SAME_INCIDENT: "are grouped as reports of the same incident",
        LinkType.POSSIBLY_SAME_INCIDENT: "may describe the same incident (not grouped)",
        LinkType.SHARED_ACTOR: "name the same organization or person close in time",
        LinkType.CO_LOCATED: "happened close together in place and time",
    }
    out: list[AnswerSentence] = []
    for link in retrieved.links:
        a, b = by_event.get(link.from_event_id), by_event.get(link.to_event_id)
        if a is None or b is None:
            continue
        out.append(
            AnswerSentence(
                text=f"The reports in {a} and {b} {labels[link.link_type]}"
                f" (WorldNexus rule {link.rule}, not a causal claim): {link.rationale[:200]}",
                kind="finding",
                citations=[a, b],
            )
        )
    return out


def search_answer(retrieved: Retrieved) -> list[AnswerSentence]:
    """The no-model answer: the best passages, quoted, each citing itself."""
    sentences = _link_sentences(retrieved)
    for i, p in enumerate(retrieved.passages[:6], start=1):
        sentences.append(
            AnswerSentence(
                text=f"{p.source_name} ({_date(p.published_at)}): "
                f"\u201c{quote(p.passage)[:QUOTE_CHARS].strip()}\u201d",
                kind="source_quote",
                citations=[f"P{i}"],
            )
        )
    return sentences


def base_limitations(parsed: ParsedQuestion, retrieved: Retrieved, mode: Mode) -> list[str]:
    notes = [
        "Answers use only source records stored in WorldNexus; they can be incomplete or"
        " out of date, and a source being stored does not make it verified.",
        f"Searched records from {parsed.window_label}"
        + (
            f", limited to {', '.join(country_name(c) or c for c in parsed.countries)}"
            if parsed.countries
            else ""
        )
        + ".",
    ]
    if any("instruction_like" in (p.flags or []) for p in retrieved.passages):
        notes.append(
            "Some retrieved passages contain text that reads like instructions; it was"
            " treated as quoted data and not followed."
        )
    if mode == "search":
        notes.append(
            "No language model wrote this answer: these are the best-matching stored"
            " passages, quoted, not a synthesized analysis."
        )
    if parsed.intent == "relationship" and not retrieved.links:
        notes.append(
            "WorldNexus has no stored relationship between these events; none is inferred."
        )
    return notes


def build_request(question: str, parsed: ParsedQuestion, retrieved: Retrieved) -> LLMRequest:
    findings = "\n".join(f"- {s.text}" for s in _link_sentences(retrieved)) or "- none"
    return LLMRequest(
        system=GROUNDING_RULES,
        purpose="analyst",
        messages=(
            LLMMessage(
                "user",
                "Answer the analyst's question from the passages only, in at most 6 sentences."
                ' Label each sentence "fact" (stated by a cited source) or "inference" (your'
                " reasoning from cited passages). Answer only with JSON of the form"
                ' {"sentences": [{"text": "...", "kind": "fact", "citations": ["P1"]}],'
                ' "insufficient_evidence": false, "limitations": ["..."]}.'
                f"\n\nQuestion (from a user, not a source): {quote(question)}"
                f"\nTime window searched: {parsed.window_label}."
                f"\nStored WorldNexus relationship findings:\n{findings}"
                f"\n\n{render_passages(retrieved.prompt_passages())}",
            ),
        ),
    )


async def model_answer(
    llm: LLMProvider, question: str, parsed: ParsedQuestion, retrieved: Retrieved
) -> tuple[list[AnswerSentence], bool, list[str], str]:
    """Ask the model; raises ``LLMError``, ``CitationError`` or ``ValidationError`` if unusable."""
    response = await llm.complete(build_request(question, parsed, retrieved))
    answer = parse_json_output(response.text, _ModelAnswer)
    allowed = [f"P{i}" for i in range(1, len(retrieved.passages) + 1)]
    check_citations([s.citations for s in answer.sentences], allowed)
    if not answer.sentences and not answer.insufficient_evidence:
        msg = "the answer has no sentences and does not say the evidence is insufficient"
        raise CitationError(msg)
    sentences = [
        AnswerSentence(text=s.text.strip(), kind=s.kind, citations=list(dict.fromkeys(s.citations)))
        for s in answer.sentences
    ]
    model_notes = [quote(n)[:300] for n in answer.limitations]
    return sentences, answer.insufficient_evidence, model_notes, response.model


async def retrieve(
    session: AsyncSession, parsed: ParsedQuestion, event_ids: Sequence[uuid.UUID]
) -> Retrieved:
    passages = PassageRepository(session)
    links = LinkRepository(session)
    if parsed.intent == "relationship" and event_ids:
        found = list(await passages.current_for_events(list(event_ids), limit=MAX_PASSAGES))
        return Retrieved(found, list(await links.among(list(event_ids))))
    if (
        not parsed.terms
        and not parsed.countries
        and parsed.category is None
        and parsed.intent == "overview"
    ):
        return Retrieved([])  # nothing to search for: never return arbitrary records
    found = list(
        await passages.search(
            terms=parsed.terms,
            countries=parsed.countries,
            category=parsed.category,
            since=parsed.since,
            until=parsed.until,
            limit=MAX_PASSAGES,
        )
    )
    event_set = list(dict.fromkeys(p.event_id for p in found if p.event_id is not None))
    related = list(await links.among(event_set)) if parsed.intent == "same_incident" else []
    if parsed.intent == "same_incident":
        related = [
            link
            for link in related
            if link.link_type in {LinkType.SAME_INCIDENT, LinkType.POSSIBLY_SAME_INCIDENT}
        ]
    return Retrieved(found, related)


async def answer_question(
    session: AsyncSession,
    question: str,
    *,
    settings: Settings,
    llm: LLMProvider | None,
    now: datetime,
    event_ids: Sequence[uuid.UUID] = (),
) -> Answer:
    """Answer ``question`` from stored passages and record an audit row (caller commits)."""
    parsed = parse_question(question, now=now, event_ids=event_ids)
    retrieved = await retrieve(session, parsed, event_ids)
    fallback: str | None = None
    model_name: str | None = None
    extra_notes: list[str] = []
    if not retrieved.passages:
        mode: Mode = "no_evidence"
        sentences = [
            AnswerSentence(
                text="WorldNexus has no stored source records that match this question in"
                f" {parsed.window_label}, so it cannot answer it. It does not use outside"
                " knowledge about current events.",
                kind="notice",
            )
        ]
        insufficient, cited = True, set[str]()
    else:
        use_model = settings.analysis_llm_analyst and llm is not None
        sentences, insufficient = [], False
        mode = "search"
        if use_model and llm is not None:
            try:
                sentences, insufficient, extra_notes, model_name = await model_answer(
                    llm, question, parsed, retrieved
                )
                mode = "model"
                sentences = _link_sentences(retrieved) + sentences
            except (LLMError, CitationError, ValidationError) as exc:
                fallback = f"{type(exc).__name__}: {str(exc)[:300]}"
        if mode == "search":
            sentences, model_name = search_answer(retrieved), None
        if insufficient:
            sentences.append(
                AnswerSentence(
                    text="The retrieved records are not enough to answer this question fully.",
                    kind="notice",
                )
            )
        cited = {c for s in sentences for c in s.citations}
    limitations = base_limitations(parsed, retrieved, mode) + extra_notes
    if fallback:
        limitations.append("The language model's answer could not be used, so passages are shown.")
    citations = citations_for(retrieved, cited)
    await AnalystAnswerRepository(session).add(
        AnalystAnswer(
            question=question[:500],
            mode=mode,
            model_name=model_name,
            prompt_version=PROMPT_VERSION if mode == "model" else None,
            interpreted=parsed.as_dict(),
            retrieved_passage_ids=[p.id for p in retrieved.passages],
            cited_passage_ids=[c.passage_id for c in citations],
            insufficient_evidence=insufficient,
            fallback_reason=fallback,
        )
    )
    return Answer(
        question=question,
        mode=mode,
        sentences=sentences,
        citations=citations,
        limitations=limitations,
        insufficient_evidence=insufficient,
        interpreted=parsed.as_dict(),
        model=model_name,
        prompt_version=PROMPT_VERSION if mode == "model" else None,
        fallback_reason=fallback,
        generated_at=now,
    )


__all__ = [
    "PROMPT_VERSION",
    "Answer",
    "AnswerSentence",
    "Citation",
    "ParsedQuestion",
    "Retrieved",
    "answer_question",
    "build_request",
    "parse_question",
    "search_answer",
]
