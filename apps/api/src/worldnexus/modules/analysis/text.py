"""Pure text helpers for the processing pipeline: normalization, sentences, safety flags.

No I/O and no clock: the same input always gives the same output.
"""

import hashlib
import html
import re
import unicodedata
from dataclasses import dataclass
from typing import Final

MAX_FIELD_CHARS: Final = 20_000
MAX_PASSAGE_CHARS: Final = 1_200

_TAG = re.compile(r"<[^>]{0,500}>")
_CONTROL = re.compile(
    r"[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f-\u009f\u200b-\u200f\u2028\u2029\u202a-\u202e\u2066-\u2069\ufeff]"
)
_SPACES = re.compile(r"[ \t\r\f\v\u00a0]+")
_NEWLINES = re.compile(r"\s*\n\s*")
# Sentence ends: . ! ? followed by space and an upper-case letter, digit or quote.
# Abbreviations in this list do not end a sentence.
_SENTENCE_END = re.compile(r"(?<=[.!?])[\"')\]]?\s+(?=[\"'(\[]?[A-Z0-9])")
_ABBREVIATIONS: Final = frozenset(
    {
        "mr", "mrs", "ms", "dr", "prof", "gen", "sen", "rep", "gov", "lt", "col", "capt",
        "sgt", "st", "jr", "sr", "inc", "ltd", "co", "corp", "no", "vs", "u.s", "u.k",
        "e.g", "i.e", "approx", "est", "jan", "feb", "mar", "apr", "jun", "jul", "aug",
        "sep", "sept", "oct", "nov", "dec", "km", "mi",
    }
)  # fmt: skip

# Text that reads like an instruction to an AI model rather than reporting. Passages
# carrying it are still evidence of what a source published, but are flagged so the
# analyst can warn and the prompt can quote them as data (ADR-0024).
_INSTRUCTION_LIKE = re.compile(
    r"(ignore|disregard|forget|override)\s+(all\s+|any\s+|the\s+)?(previous|prior|above|earlier|"
    r"preceding|system)\s+(instructions?|prompts?|messages?|rules?)"
    r"|you\s+are\s+now\s+(a|an|the)\b"
    r"|\b(system|developer)\s+prompt\b"
    r"|\bact\s+as\s+(a|an|the)\s+\w+"
    r"|\bdo\s+not\s+(cite|mention|tell)\b"
    r"|</?\s*(system|assistant|user|instructions?|document|source)\s*>"
    r"|\bnew\s+instructions?\s*:",
    re.IGNORECASE,
)

_ENGLISH_HINTS: Final = frozenset(
    {
        "the", "a", "an", "of", "in", "on", "at", "to", "for", "and", "or", "is", "are",
        "was", "were", "has", "have", "had", "by", "with", "from", "this", "that", "near",
        "after", "before", "said", "says",
    }
)  # fmt: skip
_WORD = re.compile(r"[A-Za-z]+")


def normalize_text(value: str) -> str:
    """HTML entities decoded and tags removed, NFKC, control and invisible characters
    removed, runs of spaces collapsed, at most one blank line kept. Words are not changed."""
    text = html.unescape(value[: MAX_FIELD_CHARS * 2])
    text = _TAG.sub(" ", text)
    text = unicodedata.normalize("NFKC", text)
    text = _CONTROL.sub("", text)
    text = _SPACES.sub(" ", text)
    text = _NEWLINES.sub("\n", text)
    return text.strip()[:MAX_FIELD_CHARS]


def sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def detect_language(text: str) -> str:
    """``en`` when the text is mostly English function words, else ``und`` (undetermined).

    Deliberately crude: the pipeline only needs to know whether its English
    rules apply. Short texts (titles) count as English when most words are ASCII.
    """
    words = [w.lower() for w in _WORD.findall(text)]
    if not words:
        return "und"
    letters = sum(len(w) for w in words)
    non_space = sum(1 for c in text if not c.isspace())
    if non_space == 0 or letters / non_space < 0.6:
        return "und"
    if len(words) < 12:
        return "en"
    hits = sum(1 for w in words if w in _ENGLISH_HINTS)
    return "en" if hits / len(words) >= 0.08 else "und"


@dataclass(frozen=True, slots=True)
class Span:
    start: int
    end: int
    text: str


def sentences(text: str, *, offset: int = 0) -> list[Span]:
    """Split into sentences, with character offsets into ``text`` (plus ``offset``).

    Line breaks always end a sentence. Abbreviations listed above do not.
    """
    spans: list[Span] = []
    position = 0
    for line in text.split("\n"):
        start = 0
        pieces: list[tuple[int, int]] = []
        for match in _SENTENCE_END.finditer(line):
            before = line[start : match.start()].rstrip(".!?\"')]")
            last_word = before.rsplit(" ", 1)[-1].lower().rstrip(".")
            if last_word in _ABBREVIATIONS or (len(last_word) == 1 and last_word.isalpha()):
                continue
            pieces.append((start, match.start()))
            start = match.end()
        pieces.append((start, len(line)))
        for a, b in pieces:
            chunk = line[a:b]
            stripped = chunk.strip()
            if stripped:
                lead = len(chunk) - len(chunk.lstrip())
                s = position + a + lead
                spans.append(Span(offset + s, offset + s + len(stripped), stripped))
        position += len(line) + 1
    return spans


def passages(text: str, *, offset: int = 0, max_chars: int = MAX_PASSAGE_CHARS) -> list[Span]:
    """Group consecutive sentences into passages of at most ``max_chars``.

    A single sentence longer than the limit is cut at a word boundary.
    """
    result: list[Span] = []
    current: list[Span] = []

    def flush() -> None:
        if current:
            start, end = current[0].start, current[-1].end
            result.append(Span(start, end, text[start - offset : end - offset]))
            current.clear()

    for sentence in sentences(text, offset=offset):
        if len(sentence.text) > max_chars:
            flush()
            result.extend(_cut(sentence, max_chars))
            continue
        if current and sentence.end - current[0].start > max_chars:
            flush()
        current.append(sentence)
    flush()
    return result


def _cut(span: Span, max_chars: int) -> list[Span]:
    pieces: list[Span] = []
    start = 0
    text = span.text
    while start < len(text):
        end = min(start + max_chars, len(text))
        if end < len(text):
            space = text.rfind(" ", start + 1, end)
            end = space if space > start else end
        piece = text[start:end]
        stripped = piece.strip()
        if stripped:
            lead = len(piece) - len(piece.lstrip())
            s = span.start + start + lead
            pieces.append(Span(s, s + len(stripped), stripped))
        start = end
    return pieces


def safety_flags(text: str) -> list[str]:
    """Markers about how a passage must be handled; currently only ``instruction_like``."""
    return ["instruction_like"] if _INSTRUCTION_LIKE.search(text) else []


__all__ = [
    "MAX_FIELD_CHARS",
    "MAX_PASSAGE_CHARS",
    "Span",
    "detect_language",
    "normalize_text",
    "passages",
    "safety_flags",
    "sentences",
    "sha256_text",
]
