"""Enrichment of canonical events: pure and deterministic (SYNTHETIC reports)."""

from typing import Any

import pytest

from tests.fixtures.synthetic_reports import OCCURRED, report
from worldnexus.modules.events.enrichment import (
    enrich,
    named_locations,
    normalize_title,
    title_tokens,
)
from worldnexus.modules.events.models import (
    CountryMethod,
    LocationPrecision,
    LocationStatus,
    SubcategoryMethod,
)


def test_same_event_same_enrichment() -> None:
    assert enrich(report("fixture-1")) == enrich(report("fixture-1"))


def test_titles_are_normalized_and_tokenized() -> None:
    normalized = normalize_title("FIXTURE: Protést in  Fixtureville — Día 2!")
    assert normalized == "fixture protest in fixtureville dia 2"
    assert title_tokens(normalized) == ("2", "dia", "fixture", "fixtureville", "protest")


def test_fingerprint_ignores_case_punctuation_and_record_identity() -> None:
    a = enrich(report("fixture-1", title="FIXTURE: Protest in Fixtureville"))
    b = enrich(
        report("fixture-2", source="fixture-other", title="fixture - PROTEST in fixtureville")
    )
    assert a.fingerprint == b.fingerprint
    assert a.identifiers != b.identifiers


@pytest.mark.parametrize(
    "change",
    [
        {"title": "FIXTURE: Fight in Fixtureville", "subcategory": "armed-conflict"},
        {"occurred_at": OCCURRED.replace(hour=11)},
        {"lat": 11.0},
        {"subcategory": "election"},
    ],
)
def test_fingerprint_changes_with_what_identifies_the_event(
    change: dict[str, Any],  # Any: report() keyword arguments
) -> None:
    assert (
        enrich(report("fixture-1")).fingerprint != enrich(report("fixture-1", **change)).fingerprint
    )


def test_source_country_is_normalized_and_primary() -> None:
    enrichment = enrich(report("fixture-1", country_code="UA", place_name=None))
    assert enrichment.primary_country is not None
    assert enrichment.primary_country.method is CountryMethod.SOURCE
    assert enrichment.country_codes == ("UA",)


def test_place_name_gives_the_country_when_the_source_does_not() -> None:
    # A GDELT-style place string, parsed; the report itself is synthetic.
    enrichment = enrich(report("fixture-1", place_name="Fixtureville, Fixture Oblast, Ukraine"))
    assert enrichment.primary_country is not None
    assert (enrichment.primary_country.alpha2, enrichment.primary_country.method) == (
        "UA",
        CountryMethod.PLACE_NAME,
    )
    assert enrichment.named_locations == ("Fixtureville", "Fixture Oblast")


def test_text_mentions_are_recorded_but_never_place_the_event() -> None:
    enrichment = enrich(
        report("fixture-1", place_name="Fixtureville", description="Talks with Norway and Chile.")
    )
    assert enrichment.primary_country is None
    assert {(c.alpha2, c.method) for c in enrichment.countries} == {
        ("NO", CountryMethod.TEXT),
        ("CL", CountryMethod.TEXT),
    }


def test_source_and_place_disagreeing_is_flagged() -> None:
    enrichment = enrich(report("fixture-1", country_code="NO", place_name="Fixtureville, Chile"))
    assert "country_mismatch:NO/CL" in enrichment.location.issues


def test_gdelt_actor_codes_and_names_are_resolved() -> None:
    enrichment = enrich(
        report(
            "fixture-1",
            attributes={
                "actor1_name": "UNITED STATES",
                "actor2_name": "FIXTURE POLICE",
                "actor1_country_code": "USA",
                "actor2_country_code": "AFR",  # a CAMEO region: not a country
            },
        )
    )
    methods = {(c.alpha2, c.method) for c in enrichment.countries}
    assert ("US", CountryMethod.ACTOR_CODE) in methods
    assert ("US", CountryMethod.ACTOR_NAME) in methods
    assert enrichment.organizations == ("FIXTURE POLICE",)
    assert "unresolved_country:actor_code:AFR" in enrichment.notes


def test_entities_give_organizations_and_people() -> None:
    enrichment = enrich(
        report(
            "fixture-1",
            entities=[
                {"name": "Fixture Union", "entity_type": "organization", "role": "actor"},
                {"name": "Fixture Militia", "entity_type": "group", "role": "actor"},
                {"name": "A. Fixture", "entity_type": "person", "role": "mentioned"},
            ],
        )
    )
    assert enrichment.organizations == ("Fixture Union", "Fixture Militia")
    assert enrichment.persons == ("A. Fixture",)
    assert enrichment.actor_keys == {"fixture union", "fixture militia", "a fixture"}


@pytest.mark.parametrize(
    ("place", "expected"),
    [
        ("10 km SSW of Fixtureville, CA", ("Fixtureville",)),
        ("Fixtureville, Fixture Region, Norway", ("Fixtureville", "Fixture Region")),
        ("Norway", ()),
        (None, ()),
    ],
)
def test_named_locations(place: str | None, expected: tuple[str, ...]) -> None:
    assert named_locations(place) == expected


def test_location_checks() -> None:
    assert enrich(report("fixture-1")).location.status is LocationStatus.VALID
    missing = enrich(report("fixture-1", location=None)).location
    assert (missing.status, missing.usable_for_proximity) == (LocationStatus.MISSING, False)
    null_island = enrich(report("fixture-1", lat=0.0, lon=0.0)).location
    assert null_island.status is LocationStatus.SUSPECT
    assert "null_island" in null_island.issues
    assert not null_island.usable_for_proximity
    centroid = enrich(report("fixture-1", precision="country", country_code="NO")).location
    assert centroid.status is LocationStatus.VALID
    assert centroid.precision is LocationPrecision.COUNTRY
    assert not centroid.usable_for_proximity  # a country centroid is not "near" anything


def test_subcategory_from_source_or_keyword_rule() -> None:
    from_source = enrich(report("fixture-1")).category
    assert (from_source.subcategory, from_source.subcategory_method) == (
        "civil-unrest",
        SubcategoryMethod.SOURCE,
    )
    ruled = enrich(report("fixture-1", subcategory=None, title="FIXTURE: Election in Fixtureville"))
    assert (ruled.category.subcategory, ruled.category.subcategory_method) == (
        "election",
        SubcategoryMethod.RULE,
    )
    assert ruled.category.matched_terms == ("election",)
    unclear = enrich(
        report("fixture-1", subcategory=None, title="FIXTURE: Assault in Fixtureville")
    )
    assert unclear.category.subcategory is None


def test_day_precision() -> None:
    assert enrich(report("fixture-1", attributes={"occurred_at_precision": "day"})).day_precision
    assert not enrich(report("fixture-1")).day_precision


def test_provider_identifiers_include_valid_cross_references_only() -> None:
    enrichment = enrich(
        report(
            "fixture-1",
            attributes={"cross_reference_ids": ["usgs:fx1", "usgs:fx2", "bad id", 7]},
        )
    )
    assert enrichment.identifiers == ("record:fixture-feed/fixture-1", "usgs:fx1", "usgs:fx2")
