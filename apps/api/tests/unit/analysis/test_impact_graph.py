"""Pure parts of the Global Impact Graph (ADR-0031): node ids, quotes, paging, classes."""

import uuid

import pytest

from worldnexus.modules.analysis.impact_graph import (
    CORRELATION_CLASS,
    InvalidImpactNodeError,
    _cursor,
    _next_cursor,
    mention_ref,
    parse_node_id,
    quote_around,
)
from worldnexus.modules.analysis.models import CorrelationLabel


def test_node_ids_are_parsed_and_normalized() -> None:
    event_id = uuid.uuid4()
    assert parse_node_id(f"event:{str(event_id).upper()}").id == f"event:{event_id}"
    assert parse_node_id("country:ua").id == "country:UA"
    assert parse_node_id("industry:  Energy ").id == "industry:energy"
    ref = parse_node_id("entity:company:Fixture   Power LTD")
    assert (ref.kind, ref.entity_type, ref.key) == ("entity", "company", "fixture power ltd")
    # Names may contain colons; only the first two separate the parts.
    assert parse_node_id("entity:location:Port: North").key == "port: north"


@pytest.mark.parametrize(
    "value",
    [
        "planet:mars",
        "event:not-a-uuid",
        "country:UKR",
        "country:1A",
        "industry:",
        "entity:person:Someone",
        "entity:company:",
        "industry:" + "x" * 301,
    ],
)
def test_invalid_node_ids_are_rejected(value: str) -> None:
    with pytest.raises(InvalidImpactNodeError):
        parse_node_id(value)


def test_mentions_map_to_industry_or_entity_nodes() -> None:
    assert mention_ref("industry", "Shipping").id == "industry:shipping"
    assert mention_ref("organization", "Fixture Port Authority").id == (
        "entity:organization:fixture port authority"
    )


def test_quotes_cut_at_word_boundaries_and_mark_omissions() -> None:
    text = "FIXTURE: " + "word " * 40 + "Fixture Power Ltd said power was cut. " + "tail " * 40
    start = text.index("Fixture Power Ltd")
    quote = quote_around(text, start, start + len("Fixture Power Ltd"))
    assert quote is not None and "Fixture Power Ltd" in quote
    assert quote.startswith("…") and quote.endswith("…")
    assert len(quote) < 230
    assert quote_around("Short text.", 0, 5) == "Short text."
    assert quote_around(text, None, None) is None
    assert quote_around("abc", 10, 12) is None


def test_cursor_is_a_bounded_offset() -> None:
    assert _cursor(None) == 0 and _cursor("15") == 15
    for bad in ("-1", "abc", "501"):
        with pytest.raises(InvalidImpactNodeError):
            _cursor(bad)
    assert _next_cursor(0, 15, 40) == "15"
    assert _next_cursor(30, 10, 40) is None
    assert _next_cursor(495, 10, 900) is None  # never page past the offset cap


def test_only_documented_correlations_are_direct_evidence() -> None:
    assert CORRELATION_CLASS[CorrelationLabel.DIRECTLY_DOCUMENTED] == "direct"
    assert CORRELATION_CLASS[CorrelationLabel.STRONGLY_SUPPORTED] == "inferred"
    assert CORRELATION_CLASS[CorrelationLabel.POTENTIAL_ASSOCIATION] == "inferred"
    assert CORRELATION_CLASS[CorrelationLabel.HYPOTHESIS] == "hypothetical"
    assert set(CORRELATION_CLASS) == set(CorrelationLabel)
