"""The canonical taxonomy is well formed (its database copy is checked in integration tests)."""

import re

from worldnexus.modules.events import TAXONOMY, CategoryCode
from worldnexus.modules.events.taxonomy import category_of_subcategory, subcategories_of

SLUG = re.compile(r"^[a-z0-9][a-z0-9-]*$")  # matches ck_events_category_slug_format


def test_ten_requested_categories() -> None:
    assert {code.value for code in CategoryCode} == {
        "geopolitics",
        "natural-disaster",
        "weather",
        "finance",
        "cybersecurity",
        "technology",
        "energy",
        "maritime",
        "aviation",
        "infrastructure",
    }
    assert set(TAXONOMY) == set(CategoryCode)


def test_slugs_unique_across_the_tree_and_well_formed() -> None:
    slugs = [code.value for code in CategoryCode]
    slugs += [slug for definition in TAXONOMY.values() for slug in definition.subcategories]
    assert len(slugs) == len(set(slugs))
    assert all(SLUG.match(slug) and len(slug) <= 64 for slug in slugs)


def test_every_category_has_named_subcategories() -> None:
    for definition in TAXONOMY.values():
        assert definition.name.strip() and definition.description.strip()
        assert definition.subcategories
        assert all(name.strip() for name in definition.subcategories.values())


def test_subcategory_lookup() -> None:
    assert "earthquake" in subcategories_of(CategoryCode.NATURAL_DISASTER)
    assert category_of_subcategory("ransomware") is CategoryCode.CYBERSECURITY
    assert category_of_subcategory("not-a-subcategory") is None
