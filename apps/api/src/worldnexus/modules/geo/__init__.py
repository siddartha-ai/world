"""geo module: countries and other places.

Public interface for other modules (CLAUDE.md §3): import only what is listed here.
"""

from worldnexus.modules.geo.iso3166 import (
    TRANSLATED_NAME_LANGUAGES,
    CountryMatch,
    CountryMatchKind,
    countries_in_text,
    country_name,
    name_key,
    normalize_country,
    resolve_place_country,
)
from worldnexus.modules.geo.schemas import CountryOut
from worldnexus.modules.geo.service import (
    alpha2_by_country_ids,
    countries_by_alpha2,
    country_ids_by_alpha2,
    get_country,
    list_countries,
)

__all__ = [
    "TRANSLATED_NAME_LANGUAGES",
    "CountryMatch",
    "CountryMatchKind",
    "CountryOut",
    "alpha2_by_country_ids",
    "countries_by_alpha2",
    "countries_in_text",
    "country_ids_by_alpha2",
    "country_name",
    "get_country",
    "list_countries",
    "name_key",
    "normalize_country",
    "resolve_place_country",
]
