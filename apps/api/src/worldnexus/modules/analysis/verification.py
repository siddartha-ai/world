"""Evidence and source verification rules (ADR-0027). Pure and deterministic.

What this decides, from stored records only:

- **Source-reported claims.** Counts the sources state (deaths, injured,
  missing, displaced) and earthquake magnitudes are read from key statements
  into claims such as ``deaths=12``. A statement with an incompatible value
  is contradicting evidence; a compatible but less specific one is context.
- **Origins.** Records that come from the same place count as one source,
  however many copies exist: the same publisher (host of the record's URL, or
  the provider when there is none), near-identical text (a syndicated or
  copied report), or the same declared wire service or press release.
  Statements attributed to the same speaker are one origin for a claim.
- **Labels.** Each piece of evidence is a primary source, secondary
  reporting, an official statement or an unverified report; a claim a model
  wrote is an AI inference (its ``basis``), whatever it cites.
  A label says who speaks; being reachable or stored never makes a source
  verified.
- **Assessment.** ``supported`` needs two independent origins, or the primary
  source that measured the value, and no contradiction; any independent
  contradiction makes a claim ``disputed``; anything else stays
  ``unverified``. Nothing is ever marked ``refuted`` automatically, and
  temporal order is not read as correction: a later, higher count is still a
  conflict, with a note that counts are often updated.
"""

import math
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Final, Literal
from urllib.parse import urlsplit

from worldnexus.modules.analysis.statement_rules import attribution, modality_of

VERIFICATION_VERSION: Final = "y1"
RULE_MODEL: Final = "worldnexus-verification"
SHINGLE = 5
NEAR_DUPLICATE = 0.5  # Jaccard similarity of word 5-shingles
SHORT_TEXT_WORDS = 12  # below this, only identical text counts as a copy
LATE_RETRIEVAL = timedelta(days=7)
MAGNITUDE_TOLERANCE = 0.2

Measure = Literal["deaths", "injured", "missing", "displaced", "magnitude"]
Stance = Literal["supports", "refutes", "context"]
Label = Literal[
    "primary_source",
    "secondary_reporting",
    "official_statement",
    "unverified_report",
]
Status = Literal["supported", "disputed", "unverified"]

MEASURE_NAMES: Final[dict[str, str]] = {
    "deaths": "deaths",
    "injured": "people injured",
    "missing": "people missing",
    "displaced": "people displaced or evacuated",
    "magnitude": "magnitude",
}

# --- reading values from statements -------------------------------------------------

_NUMBER_WORDS: Final = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
    "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13,
    "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18,
    "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "hundred": 100,
    "dozens": 24, "dozen": 12, "hundreds": 200, "thousands": 2000,
}  # fmt: skip
_VAGUE: Final = frozenset({"dozens", "hundreds", "thousands"})
_NUM = (
    r"(?<![\d.,])(?<!no )(?P<n>\d{1,3}(?:,\d{3})+|\d+|" + "|".join(_NUMBER_WORDS) + r")(?![\d.]\d)"
)
_QUAL = (
    r"(?:(?P<q>at least|more than|over|upwards of|up to|as many as|fewer than|less than"
    r"|about|around|approximately|roughly|nearly|almost|some|an estimated)\s+)?"
)
_WORDS: Final[dict[str, str]] = {
    "deaths": r"killed|dead|deaths?|died|fatalities|lives\s+lost|perished",
    "injured": r"injured|injuries|wounded|hurt",
    "missing": r"missing|unaccounted\s+for",
    "displaced": r"displaced|evacuated|evacuees|homeless|forced\s+from\s+their\s+homes",
}
_FILLER = r"(?:[A-Za-z'-]+\s+){0,3}?"
_AUX = r"(?:(?:were|was|are|is|have\s+been|has\s+been|had\s+been|remain|remained)\s+)?"
_COUNT_AFTER: Final = {
    m: re.compile(rf"\b{_QUAL}{_NUM}\s+{_FILLER}{_AUX}(?:{w})\b", re.I) for m, w in _WORDS.items()
}
_VERB_BEFORE: Final = {
    "deaths": re.compile(
        rf"\b(?:killing|killed|death\s+toll\s+(?:\w+\s+){{0,2}}?(?:to|at|of|is|was|reached|"
        rf"stands\s+at|stood\s+at))\s+{_QUAL}{_NUM}\b",
        re.I,
    ),
    "injured": re.compile(rf"\b(?:injuring|wounding|injured|wounded)\s+{_QUAL}{_NUM}\b", re.I),
    "displaced": re.compile(
        rf"\b(?:displacing|evacuating|displaced|evacuated)\s+{_QUAL}{_NUM}\b", re.I
    ),
    "missing": re.compile(rf"\bleaving\s+{_QUAL}{_NUM}\s+(?:people\s+)?missing\b", re.I),
}
_NONE: Final = {
    "deaths": re.compile(
        r"\b(?:no\s+(?:deaths|fatalities|casualties)|no\s+one\s+(?:was|has\s+been)\s+killed"
        r"|no\s+one\s+died|nobody\s+(?:was\s+)?(?:killed|died))\b",
        re.I,
    ),
    "injured": re.compile(
        r"\b(?:no\s+injuries|no\s+one\s+(?:was|has\s+been)\s+(?:injured|hurt)"
        r"|nobody\s+(?:was\s+)?(?:injured|hurt))\b",
        re.I,
    ),
}
_MAGNITUDE: Final = re.compile(
    r"\b(?:magnitude[- ](?P<a>\d(?:\.\d)?)|(?P<b>\d\.\d)[- ]magnitude|M\s?(?P<c>\d\.\d))\b"
)


@dataclass(frozen=True, slots=True)
class Value:
    """A stated value as an interval: exact, a lower or upper bound, or approximate."""

    low: float
    high: float
    text: str  # canonical wording: "12", "at least 10", "about 50", "none", "5.1"

    def overlaps(self, other: "Value") -> bool:
        return self.low <= other.high and other.low <= self.high


@dataclass(frozen=True, slots=True)
class Mention:
    measure: Measure
    value: Value

    @property
    def key(self) -> str:
        return f"{self.measure}={self.value.text}"


def _number(raw: str) -> float:
    word = raw.lower()
    if word in _NUMBER_WORDS:
        return float(_NUMBER_WORDS[word])
    return float(raw.replace(",", ""))


def _value(raw: str, qualifier: str | None) -> Value:
    n = _number(raw)
    shown = f"{int(n):,}" if n.is_integer() else str(n)
    q = (qualifier or "").lower()
    if raw.lower() in _VAGUE:
        return Value(n / 2, n * 5, raw.lower())
    if q in {"at least", "more than", "over", "upwards of"}:
        return Value(n, math.inf, f"at least {shown}")
    if q in {"up to", "as many as", "fewer than", "less than"}:
        return Value(0, n, f"up to {shown}")
    if q:
        return Value(math.floor(n * 0.9), math.ceil(n * 1.1), f"about {shown}")
    return Value(n, n, shown)


def mentions(statement: str) -> list[Mention]:
    """The counts and magnitudes a statement states, in order, without duplicates."""
    found: dict[str, Mention] = {}
    for measure, pattern in _NONE.items():
        if pattern.search(statement):
            mention = Mention(measure, Value(0, 0, "none"))  # type: ignore[arg-type]
            found.setdefault(mention.key, mention)
    for measures in (_COUNT_AFTER, _VERB_BEFORE):
        for measure, pattern in measures.items():
            for match in pattern.finditer(statement):
                mention = Mention(measure, _value(match.group("n"), match.group("q")))  # type: ignore[arg-type]
                found.setdefault(mention.key, mention)
    for match in _MAGNITUDE.finditer(statement):
        raw = match.group("a") or match.group("b") or match.group("c")
        v = float(raw)
        mention = Mention(
            "magnitude", Value(v - MAGNITUDE_TOLERANCE, v + MAGNITUDE_TOLERANCE, f"{v:.1f}")
        )
        found.setdefault(mention.key, mention)
    return list(found.values())


def claim_statement(mention: Mention) -> str:
    if mention.measure == "magnitude":
        return f"The earthquake's magnitude was reported as {mention.value.text}."
    if mention.value.text == "none":
        return f"Sources report no {MEASURE_NAMES[mention.measure]}."
    return f"Reported {MEASURE_NAMES[mention.measure]}: {mention.value.text}."


def stance_of(claim: Mention, stated: Sequence[Mention]) -> Stance | None:
    """How a record's mentions of the claim's measure bear on the claim; None: silent."""
    same = [m for m in stated if m.measure == claim.measure]
    if not same:
        return None
    if any(m.value == claim.value for m in same):
        return "supports"
    if any(m.value.overlaps(claim.value) for m in same):
        return "context"
    return "refutes"


# --- origins --------------------------------------------------------------------------

_WIRES: Final = (
    "Reuters", "AP", "Associated Press", "AFP", "Agence France-Presse", "Xinhua", "PTI",
    "ANI", "UPI", "dpa", "EFE", "Kyodo", "Yonhap", "Bloomberg", "ANSA", "Anadolu", "IANS",
)  # fmt: skip
_WIRE_TAG: Final = re.compile(
    r"\((" + "|".join(re.escape(w) for w in _WIRES) + r")\)"
    r"|\b(" + "|".join(re.escape(w) for w in _WIRES) + r") reported\b"
)
_RELEASE: Final = re.compile(
    r"\b(?:press|news|media) release\b|\bsaid in a (?:written )?statement\b"
    r"|\bin a statement (?:issued|released|posted)\b",
    re.I,
)
_WORD: Final = re.compile(r"[a-z0-9]+")
_OFFICIAL: Final = re.compile(
    r"\b(?:ministry|minister|government|police|officials?|agency|authority|authorities|"
    r"department|president|prime minister|governor|mayor|army|military|spokes(?:man|woman|person)|"
    r"embassy|council|commission|coast guard|fire service|civil defen[cs]e|survey)\b",
    re.I,
)
_ANONYMOUS: Final = re.compile(
    r"\b(?:sources said|a source said|people familiar with|asked not to be named|"
    r"speaking on condition of anonymity|unnamed)\b",
    re.I,
)


@dataclass(frozen=True, slots=True)
class RecordEvidence:
    """What verification knows about one stored record."""

    record_id: str
    source_slug: str
    source_name: str
    source_type: str  # primary | official | news | aggregator | unknown
    source_url: str | None
    published_at: datetime | None
    retrieved_at: datetime
    text: str  # current normalized text ("" when the pipeline has not extracted it)
    statements: tuple[tuple[str, str, str | None], ...]  # (statement, modality, attributed_to)


@dataclass(frozen=True, slots=True)
class Origin:
    key: str
    note: str
    record_ids: tuple[str, ...]


def publisher_of(record: RecordEvidence) -> str:
    if record.source_url:
        host = (urlsplit(record.source_url).hostname or "").lower().removeprefix("www.")
        if host:
            return host
    return f"provider:{record.source_slug}"


def declared_origin(text: str) -> str | None:
    """A wire service or press release the text says it carries."""
    wire = _WIRE_TAG.search(text)
    if wire:
        name = (wire.group(1) or wire.group(2)).lower()
        aliases = {"associated press": "ap", "agence france-presse": "afp"}
        return f"wire:{aliases.get(name, name)}"
    if _RELEASE.search(text):
        return "release"
    return None


def shingles(text: str) -> frozenset[str]:
    words = _WORD.findall(text.lower())
    if len(words) < SHORT_TEXT_WORDS:
        return frozenset({" ".join(words)}) if words else frozenset()
    return frozenset(" ".join(words[i : i + SHINGLE]) for i in range(len(words) - SHINGLE + 1))


def similarity(a: frozenset[str], b: frozenset[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


class _UnionFind:
    def __init__(self, items: Iterable[str]) -> None:
        self.parent = {i: i for i in items}

    def find(self, item: str) -> str:
        while self.parent[item] != item:
            self.parent[item] = self.parent[self.parent[item]]
            item = self.parent[item]
        return item

    def union(self, a: str, b: str) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[max(ra, rb)] = min(ra, rb)


def origins(records: Sequence[RecordEvidence]) -> dict[str, Origin]:
    """Group records into origins; returns each record's origin, by record id."""
    by_id = {r.record_id: r for r in records}
    uf = _UnionFind(by_id)
    reasons: dict[frozenset[str], set[str]] = {}

    def join(a: str, b: str, reason: str) -> None:
        reasons.setdefault(frozenset({a, b}), set()).add(reason)
        uf.union(a, b)

    publishers: dict[str, str] = {}
    declared: dict[str, str] = {}
    texts = {r.record_id: shingles(r.text) for r in records}
    ordered = sorted(by_id)
    for rid in ordered:
        record = by_id[rid]
        pub = publisher_of(record)
        if pub in publishers:
            join(publishers[pub], rid, f"same publisher ({pub.removeprefix('provider:')})")
        else:
            publishers[pub] = rid
        carried = declared_origin(record.text)
        if carried and carried != "release":
            if carried in declared:
                join(declared[carried], rid, f"both carry the same {carried[5:]} wire report")
            else:
                declared[carried] = rid
    for i, a in enumerate(ordered):
        for b in ordered[i + 1 :]:
            if similarity(texts[a], texts[b]) >= NEAR_DUPLICATE:
                join(a, b, "near-identical text (syndicated or copied)")
            elif (
                declared_origin(by_id[a].text) == "release" == declared_origin(by_id[b].text)
                and similarity(texts[a], texts[b]) >= NEAR_DUPLICATE / 2
            ):
                join(a, b, "both repeat the same press release or statement")
    groups: dict[str, list[str]] = {}
    for rid in ordered:
        groups.setdefault(uf.find(rid), []).append(rid)
    out: dict[str, Origin] = {}
    for root, members in groups.items():
        notes = sorted(
            {reason for pair, rs in reasons.items() if pair <= set(members) for reason in rs}
        )
        record = by_id[root]
        key = f"{publisher_of(record)}#{root[:8]}"
        note = (
            "; ".join(notes)
            if notes
            else f"single report from {publisher_of(record).removeprefix('provider:')}"
        )
        origin = Origin(key, note[:500], tuple(members))
        for rid in members:
            out[rid] = origin
    return out


# --- labels and quality ---------------------------------------------------------------


def label_for(source_type: str, modality: str | None, attributed_to: str | None) -> Label:
    """Who speaks in this evidence. Accessible or stored never means verified."""
    if modality == "speculative":
        return "unverified_report"
    if source_type == "primary":
        return "primary_source"
    if source_type == "official":
        return "official_statement"
    if attributed_to and _OFFICIAL.search(attributed_to):
        return "official_statement"
    if source_type in {"news", "aggregator"}:
        return "secondary_reporting"
    return "unverified_report"


def quality_of(
    record: RecordEvidence, label: Label, excerpt: str | None, *, copy: bool
) -> tuple[Literal["high", "medium", "low"], list[str]]:
    flags: list[str] = []
    if record.published_at is None:
        flags.append("no_publication_date")
    elif record.retrieved_at - record.published_at > LATE_RETRIEVAL:
        flags.append("retrieved_late")
    if not record.source_url:
        flags.append("no_link")
    if label == "unverified_report":
        flags.append("unverified")
    if excerpt and _ANONYMOUS.search(excerpt):
        flags.append("anonymous_attribution")
    if copy:
        flags.append("copy_of_other_report")
    if record.source_type == "unknown":
        flags.append("source_type_unreviewed")
    if label == "unverified_report" or len(flags) >= 2:
        return "low", flags
    if label in {"primary_source", "official_statement"} and not flags:
        return "high", flags
    return "medium", flags


# --- assessment -----------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class EvidenceItem:
    record_id: str
    stance: Stance
    label: Label
    origin_key: str
    origin_note: str
    excerpt: str | None
    modality: str | None
    attributed_to: str | None
    published_at: datetime | None
    retrieved_at: datetime
    quality: Literal["high", "medium", "low"]
    quality_flags: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Assessment:
    status: Status
    confidence: Decimal
    supporting_reports: int
    contradicting_reports: int
    independent_supporting: int
    independent_contradicting: int
    rationale: str


def _speaker(attributed_to: str | None) -> str | None:
    if not attributed_to:
        return None
    words = _WORD.findall(attributed_to.lower())
    words = [w for w in words if w != "the"]
    return " ".join(words) or None


def independent_groups(items: Sequence[EvidenceItem]) -> list[set[str]]:
    """Origins among ``items``, merged further when statements quote the same speaker."""
    uf = _UnionFind(i.origin_key for i in items)
    speakers: dict[str, str] = {}
    for item in items:
        speaker = _speaker(item.attributed_to)
        if speaker is None:
            continue
        if speaker in speakers:
            uf.union(speakers[speaker], item.origin_key)
        else:
            speakers[speaker] = item.origin_key
    groups: dict[str, set[str]] = {}
    for item in items:
        groups.setdefault(uf.find(item.origin_key), set()).add(item.record_id)
    return list(groups.values())


def assess(items: Sequence[EvidenceItem], *, measure: str | None = None) -> Assessment:
    counted = [i for i in items if i.label != "unverified_report"]
    supporting = [i for i in counted if i.stance == "supports"]
    contradicting = [i for i in counted if i.stance == "refutes"]
    sup_groups = independent_groups(supporting)
    con_groups = independent_groups(contradicting)
    sup_reports = len({i.record_id for i in items if i.stance == "supports"})
    con_reports = len({i.record_id for i in items if i.stance == "refutes"})
    sup_n, con_n = len(sup_groups), len(con_groups)
    primary = any(i.label == "primary_source" for i in supporting)
    unverified_only = len(supporting) < sup_reports
    parts = [
        f"{sup_reports} supporting report(s) from {sup_n} independent origin(s)",
        f"{con_reports} contradicting report(s) from {con_n} independent origin(s)",
    ]
    if unverified_only:
        parts.append("unverified or speculative reports are not counted")
    if sup_n and con_n:
        status: Status = "disputed"
        confidence = Decimal(round(0.5 * sup_n / (sup_n + con_n), 2))
        if measure and measure != "magnitude":
            parts.append("counts are often revised as reporting continues")
    elif sup_n >= 2 or (primary and sup_n >= 1):
        status = "supported"
        confidence = Decimal(min(0.9, 0.6 + 0.1 * (sup_n - 2) + (0.1 if primary else 0)))
        confidence = confidence.quantize(Decimal("0.01"))
        if sup_n < 2:
            parts.append("the primary source that measured it")
    else:
        status = "unverified"
        confidence = Decimal("0.25") if sup_n else Decimal("0.10")
        if sup_reports > sup_n and sup_n == 1:
            parts.append("several reports, but one origin: not independent confirmation")
    return Assessment(
        status,
        confidence.quantize(Decimal("0.01")),
        sup_reports,
        con_reports,
        sup_n,
        con_n,
        "; ".join(parts) + ".",
    )


@dataclass
class ReportedClaim:
    """A source-reported claim and its evidence, before storage."""

    mention: Mention
    evidence: list[EvidenceItem] = field(default_factory=list)

    @property
    def key(self) -> str:
        return self.mention.key


def _item(
    record: RecordEvidence,
    origin: Origin,
    stance: Stance,
    excerpt: str | None,
    modality: str | None,
    attributed_to: str | None,
) -> EvidenceItem:
    label = label_for(record.source_type, modality, attributed_to)
    if stance == "supports" and label == "unverified_report" and modality == "speculative":
        stance = "context"  # a hedge is never support
    copy = origin.record_ids[0] != record.record_id
    quality, flags = quality_of(record, label, excerpt, copy=copy)
    return EvidenceItem(
        record.record_id,
        stance,
        label,
        origin.key,
        origin.note,
        excerpt[:2000] if excerpt else None,
        modality,
        attributed_to,
        record.published_at,
        record.retrieved_at,
        quality,
        tuple(flags),
    )


def reported_claims(records: Sequence[RecordEvidence]) -> list[ReportedClaim]:
    """Source-reported claims across ``records`` with supporting, contradicting and
    context evidence from every record that mentions the same measure."""
    by_origin = origins(records)
    stated: dict[str, list[tuple[Mention, str, str, str | None]]] = {}
    for record in records:
        for text, modality, attributed in record.statements:
            for mention in mentions(text):
                stated.setdefault(record.record_id, []).append(
                    (mention, text, modality, attributed)
                )
    claims: dict[str, ReportedClaim] = {}
    for rows in stated.values():
        for mention, *_ in rows:
            claims.setdefault(mention.key, ReportedClaim(mention))
    for claim in claims.values():
        for record in records:
            rows = stated.get(record.record_id, [])
            stance = stance_of(claim.mention, [m for m, *_ in rows])
            if stance is None:
                continue
            # The statement that decided the stance is the excerpt shown.
            pick = next(
                (
                    r
                    for r in rows
                    if r[0].measure == claim.mention.measure
                    and (
                        (stance == "supports" and r[0].value == claim.mention.value)
                        or (stance == "context" and r[0].value.overlaps(claim.mention.value))
                        or stance == "refutes"
                    )
                ),
                rows[0],
            )
            _, text, modality, attributed = pick
            claim.evidence.append(
                _item(record, by_origin[record.record_id], stance, text, modality, attributed)
            )
    return sorted(claims.values(), key=lambda c: c.key)


def cited_evidence(
    records: Mapping[str, RecordEvidence],
    origins_by_record: Mapping[str, Origin],
    citations: Sequence[tuple[str, str | None]],
) -> list[EvidenceItem]:
    """Evidence for a summary claim: the records it cites, each labelled. Whether the
    claim itself is an AI inference is the claim's ``basis``, not the evidence's label."""
    out: list[EvidenceItem] = []
    for record_id, excerpt in citations:
        record = records.get(record_id)
        if record is None:
            continue
        modality = modality_of(excerpt)[0] if excerpt else None
        out.append(
            _item(
                record,
                origins_by_record[record_id],
                "supports",
                excerpt,
                modality,
                attribution(excerpt) if excerpt else None,
            )
        )
    return out


__all__ = [
    "RULE_MODEL",
    "VERIFICATION_VERSION",
    "Assessment",
    "EvidenceItem",
    "Mention",
    "Origin",
    "RecordEvidence",
    "ReportedClaim",
    "Value",
    "assess",
    "cited_evidence",
    "claim_statement",
    "declared_origin",
    "independent_groups",
    "label_for",
    "mentions",
    "origins",
    "publisher_of",
    "quality_of",
    "reported_claims",
    "stance_of",
]
