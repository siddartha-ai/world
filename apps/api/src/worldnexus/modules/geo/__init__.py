"""geo module: countries and other places.

Public interface for other modules (CLAUDE.md §3): import only what is listed here.
"""

from worldnexus.modules.geo.iso3166 import (
    CountryMatch,
    CountryMatchKind,
    countries_in_text,
    country_name,
    name_key,
    normalize_country,
    resolve_place_country,
)
from worldnexus.modules.geo.service import alpha2_by_country_ids, country_ids_by_alpha2

__all__ = [
    "CountryMatch",
    "CountryMatchKind",
    "alpha2_by_country_ids",
    "countries_in_text",
    "country_ids_by_alpha2",
    "country_name",
    "name_key",
    "normalize_country",
    "resolve_place_country",
]
