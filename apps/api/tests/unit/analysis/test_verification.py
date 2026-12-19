"""Unit tests for evidence and source verification rules (ADR-0027).

Every record and statement here is SYNTHETIC test input; none describes a real event.
"""

from datetime import UTC, datetime, timedelta

import pytest

from worldnexus.modules.analysis.verification import (
    RecordEvidence,
    assess,
    claim_statement,
    declared_origin,
    label_for,
    mentions,
    origins,
    reported_claims,
)

T0 = datetime(2026, 1, 20, 12, 0, tzinfo=UTC)
WIRE = (
    "FIXTURE: (Reuters) At least 12 people were killed when an earthquake struck near"
    " Fixtureville, rescue officials said, as teams searched collapsed buildings overnight."
)


def record(
    rid: str,
    *,
    host: str | None = None,
    source_type: str = "news",
    text: str = "",
    statements: tuple[tuple[str, str, str | None], ...] = (),
    published: datetime | None = T0 - timedelta(hours=1),
    slug: str = "fixture-feed",
) -> RecordEvidence:
    return RecordEvidence(
        record_id=rid,
        source_slug=slug,
        source_name=f"Fixture {rid}",
        source_type=source_type,
        source_url=f"https://{host}/fixture/{rid}" if host else None,
        published_at=published,
        retrieved_at=T0,
        text=text or " ".join(s for s, _, _ in statements),
        statements=statements,
    )


def said(
    text: str, modality: str = "reported", who: str | None = None
) -> tuple[str, str, str | None]:
    return (text, modality, who)


@pytest.mark.parametrize(
    ("statement", "keys"),
    [
        ("At least 12 people were killed and 30 injured.", {"deaths=at least 12", "injured=30"}),
        ("The death toll rose to 15, officials said.", {"deaths=15"}),
        ("A magnitude 5.1 earthquake struck, killing three.", {"deaths=3", "magnitude=5.1"}),
        ("No one was killed, police said.", {"deaths=none"}),
        ("Some 2,000 residents were evacuated.", {"displaced=about 2,000"}),
        ("The M 4.9 quake injured dozens.", {"injured=dozens", "magnitude=4.9"}),
        ("The storm left 5 people missing.", {"missing=5"}),
        ("The bridge is 40 metres long.", set()),
    ],
)
def test_mentions_read_counts_and_magnitudes(statement: str, keys: set[str]) -> None:
    assert {m.key for m in mentions(statement)} == keys


def test_claim_statements_are_plain_and_say_reported() -> None:
    [twelve] = mentions("12 people were killed.")
    [none] = mentions("Nobody was killed.")
    assert claim_statement(twelve) == "Reported deaths: 12."
    assert claim_statement(none) == "Sources report no deaths."


def test_declared_origins() -> None:
    assert declared_origin(WIRE) == "wire:reuters"
    assert declared_origin("FIXTURE: (Associated Press) A storm hit.") == "wire:ap"
    assert declared_origin("The ministry said in a statement that roads were closed.") == (
        "release"
    )
    assert declared_origin("A local reporter saw the damage.") is None


def test_same_publisher_and_copied_text_are_one_origin() -> None:
    groups = origins(
        [
            record("a", host="www.news-a.example", text="FIXTURE: first story about the quake"),
            record("b", host="news-a.example", text="FIXTURE: a second, different story here"),
            record("c", host="news-c.example", text=WIRE),
            record("d", host="news-d.example", text=WIRE.replace("overnight", "on Monday")),
            record("e", host="news-e.example", text="FIXTURE: an independent eyewitness account"),
        ]
    )
    assert groups["a"] is groups["b"] and "same publisher (news-a.example)" in groups["a"].note
    assert groups["c"] is groups["d"]
    assert "wire report" in groups["c"].note or "near-identical" in groups["c"].note
    assert len({o.key for o in groups.values()}) == 3
    assert groups["e"].note.startswith("single report")


def test_records_without_links_group_by_provider() -> None:
    groups = origins([record("a", slug="fixture-x"), record("b", slug="fixture-x")])
    assert groups["a"] is groups["b"]


@pytest.mark.parametrize(
    ("source_type", "modality", "who", "label"),
    [
        ("primary", "asserted", None, "primary_source"),
        ("official", "reported", None, "official_statement"),
        ("news", "reported", "the Interior Ministry", "official_statement"),
        ("news", "asserted", None, "secondary_reporting"),
        ("aggregator", "reported", "witnesses", "secondary_reporting"),
        ("primary", "speculative", None, "unverified_report"),
        ("unknown", "asserted", None, "unverified_report"),
    ],
)
def test_labels_say_who_speaks_never_verified(
    source_type: str, modality: str, who: str | None, label: str
) -> None:
    assert label_for(source_type, modality, who) == label


def test_many_copies_of_one_report_stay_unverified() -> None:
    copies = [
        record(r, host=f"news-{r}.example", text=WIRE, statements=(said(WIRE),))
        for r in ("a", "b", "c", "d")
    ]
    [claim] = reported_claims(copies)
    result = assess(claim.evidence, measure="deaths")
    assert (result.supporting_reports, result.independent_supporting) == (4, 1)
    assert result.status == "unverified"
    assert "one origin" in result.rationale


def test_two_independent_reports_support_and_a_conflict_disputes() -> None:
    a = record("a", host="a.example", statements=(said("FIXTURE: 12 people were killed."),))
    b = record("b", host="b.example", statements=(said("FIXTURE: Twelve people died there."),))
    claims = {c.key: c for c in reported_claims([a, b])}
    assert assess(claims["deaths=12"].evidence).status == "supported"

    c = record("c", host="c.example", statements=(said("FIXTURE: 30 people were killed."),))
    claims = {c.key: c for c in reported_claims([a, b, c])}
    twelve = assess(claims["deaths=12"].evidence, measure="deaths")
    thirty = assess(claims["deaths=30"].evidence, measure="deaths")
    assert (twelve.status, twelve.independent_supporting, twelve.independent_contradicting) == (
        "disputed",
        2,
        1,
    )
    assert thirty.status == "disputed"
    assert twelve.confidence > thirty.confidence
    assert "revised" in twelve.rationale


def test_compatible_values_are_context_not_contradiction() -> None:
    a = record(
        "a", host="a.example", statements=(said("FIXTURE: At least 10 people were killed."),)
    )
    b = record("b", host="b.example", statements=(said("FIXTURE: 12 people were killed."),))
    claims = {c.key: c for c in reported_claims([a, b])}
    stances = {i.record_id: i.stance for i in claims["deaths=12"].evidence}
    assert stances == {"a": "context", "b": "supports"}
    assert assess(claims["deaths=12"].evidence).status == "unverified"


def test_the_same_speaker_quoted_twice_is_one_origin() -> None:
    a = record(
        "a",
        host="a.example",
        statements=(
            said(
                "FIXTURE: 12 people were killed, the Fixture Police said.", who="the Fixture Police"
            ),
        ),
    )
    b = record(
        "b",
        host="b.example",
        statements=(said("FIXTURE: Fixture Police said 12 people died.", who="Fixture Police"),),
    )
    [claim] = reported_claims([a, b])
    result = assess(claim.evidence)
    assert (result.supporting_reports, result.independent_supporting) == (2, 1)
    assert result.status == "unverified"
    assert {i.label for i in claim.evidence} == {"official_statement"}


def test_a_primary_source_alone_supports_what_it_measured() -> None:
    quake = record(
        "a",
        host="seismic.example",
        source_type="primary",
        statements=(said("FIXTURE: A magnitude 5.1 earthquake struck.", "asserted"),),
    )
    [claim] = reported_claims([quake])
    result = assess(claim.evidence, measure="magnitude")
    assert result.status == "supported"
    assert claim.evidence[0].quality == "high"


def test_speculation_and_unreviewed_sources_are_never_support() -> None:
    hedge = record(
        "a",
        host="a.example",
        statements=(said("FIXTURE: The dam could fail, killing up to 200.", "speculative"),),
    )
    blog = record(
        "b",
        host="b.example",
        source_type="unknown",
        published=None,
        statements=(said("FIXTURE: 7 people were killed, sources said.", "reported"),),
    )
    claims = {c.key: c for c in reported_claims([hedge, blog])}
    hedge_item = next(i for i in claims["deaths=up to 200"].evidence if i.record_id == "a")
    assert (hedge_item.stance, hedge_item.label, hedge_item.quality) == (
        "context",
        "unverified_report",
        "low",
    )
    seven = claims["deaths=7"].evidence
    blog_item = next(i for i in seven if i.record_id == "b")
    assert "no_publication_date" in blog_item.quality_flags
    assert "anonymous_attribution" in blog_item.quality_flags
    assert "source_type_unreviewed" in blog_item.quality_flags
    for claim in claims.values():
        assert assess(claim.evidence).status == "unverified"


def test_assessment_is_deterministic() -> None:
    a = record("a", host="a.example", statements=(said("FIXTURE: 12 people were killed."),))
    b = record("b", host="b.example", statements=(said("FIXTURE: 30 people were killed."),))
    first = [(c.key, assess(c.evidence)) for c in reported_claims([a, b])]
    second = [(c.key, assess(c.evidence)) for c in reported_claims([b, a])]
    assert first == second
