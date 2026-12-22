"""Deterministic key-statement rules: which sentences state checkable facts, and how
sure the text itself is about them (ADR-0025).

A statement's *modality* is what the article commits to, not whether it is
true:

- ``speculative``: the text hedges or predicts ("may", "could", "expected
  to", "feared", "unconfirmed"...). Never shown as an established fact.
- ``reported``: the text attributes it to someone ("said", "according to").
- ``asserted``: the text states it in its own voice.

Speculation wins over attribution ("officials said the dam could fail" is
speculative), and the cues are matched as whole words. Statements are always
verbatim sentences of the stored text, with their offsets.
"""

import re
from dataclasses import dataclass
from typing import Final, Literal

from worldnexus.modules.analysis.text import sentences

RULES_VERSION: Final = "f1"
MAX_STATEMENTS: Final = 20
MIN_CHARS: Final = 25
MAX_CHARS: Final = 600

Modality = Literal["asserted", "reported", "speculative"]
MODALITY_STRENGTH: Final[dict[str, int]] = {"asserted": 0, "reported": 1, "speculative": 2}

SPECULATIVE_CUES: Final = (
    "may",
    "might",
    "could",
    "would",
    "possibly",
    "perhaps",
    "probably",
    "likely",
    "unlikely",
    "expected to",
    "is expected",
    "are expected",
    "forecast to",
    "projected to",
    "feared",
    "fears",
    "suspected",
    "unconfirmed",
    "rumor",
    "rumors",
    "rumour",
    "rumours",
    "speculation",
    "speculated",
    "allegedly",
    "alleged",
    "believed to",
    "appears to",
    "appeared to",
    "potential",
    "potentially",
    "if confirmed",
)
REPORTING_CUES: Final = (
    "said",
    "says",
    "according to",
    "reported",
    "reports",
    "told",
    "announced",
    "stated",
    "claimed",
    "claims",
    "confirmed",
    "warned",
    "estimated",
)

_SPECULATIVE = re.compile(rf"\b(?:{'|'.join(re.escape(c) for c in SPECULATIVE_CUES)})\b", re.I)
_REPORTING = re.compile(rf"\b(?:{'|'.join(re.escape(c) for c in REPORTING_CUES)})\b", re.I)
# A sentence is worth keeping when it carries a number, names something (a
# capitalized word that is not the sentence's first word), or attributes or
# hedges a claim (so speculation is recorded as speculation, not dropped).
_HAS_NUMBER = re.compile(r"\d")
# Not after a label ("Breaking: Developing story" names nothing).
_INNER_NAME = re.compile(r"(?<=[\w,] )[A-Z][\w'-]+")
# Up to six capitalized words, each separated by exactly one whitespace character.
# The separator must not be optional: `(?:[A-Z][\w'&.-]*\s?){1,6}` lets a run of
# capitals split into words in exponentially many ways (ReDoS on untrusted text).
# Words are bounded too: unbounded, a long run of capitals is rescanned from every
# position, which takes quadratic time.
_WORD = r"[A-Z][\w'&.-]{0,60}"
_NAME = rf"{_WORD}(?:\s{_WORD}){{0,5}}"
_ATTRIBUTION = re.compile(
    rf"\baccording to ((?:the )?{_NAME})"
    rf"|({_NAME})\s+(?:said|says|told|announced|stated|reported|confirmed)\b"
)


@dataclass(frozen=True, slots=True)
class Statement:
    text: str
    start: int
    end: int
    modality: Modality
    cues: tuple[str, ...]
    attributed_to: str | None


def modality_of(text: str) -> tuple[Modality, tuple[str, ...]]:
    """The modality the wording of ``text`` commits to, and the cues that decided it."""
    speculative = [m.group(0).lower() for m in _SPECULATIVE.finditer(text)]
    if speculative:
        return "speculative", tuple(dict.fromkeys(speculative))
    reporting = [m.group(0).lower() for m in _REPORTING.finditer(text)]
    if reporting:
        return "reported", tuple(dict.fromkeys(reporting))
    return "asserted", ()


def weaker_claim(a: Modality, b: Modality) -> Modality:
    """The less committal of two modalities: a model can never upgrade a hedge to a fact."""
    return a if MODALITY_STRENGTH[a] >= MODALITY_STRENGTH[b] else b


def attribution(text: str) -> str | None:
    match = _ATTRIBUTION.search(text)
    if not match:
        return None
    name = (match.group(1) or match.group(2) or "").strip()
    return name[:200] or None


def _is_factual(sentence: str) -> bool:
    if sentence.rstrip().endswith("?"):
        return False
    if not MIN_CHARS <= len(sentence) <= MAX_CHARS:
        return False
    return bool(
        _HAS_NUMBER.search(sentence)
        or _INNER_NAME.search(sentence)
        or _REPORTING.search(sentence)
        or _SPECULATIVE.search(sentence)
    )


def key_statements(text: str, *, limit: int = MAX_STATEMENTS) -> list[Statement]:
    """Factual-looking sentences of ``text`` in order, each with its modality."""
    found: list[Statement] = []
    for span in sentences(text):
        sentence = span.text.strip()
        if not _is_factual(sentence):
            continue
        offset = span.text.find(sentence)
        modality, cues = modality_of(sentence)
        found.append(
            Statement(
                sentence,
                span.start + offset,
                span.start + offset + len(sentence),
                modality,
                cues,
                attribution(sentence),
            )
        )
        if len(found) >= limit:
            break
    return found


__all__ = [
    "MODALITY_STRENGTH",
    "RULES_VERSION",
    "Modality",
    "Statement",
    "attribution",
    "key_statements",
    "modality_of",
    "weaker_claim",
]
