"""geo module: countries and other places.

Public interface for other modules (CLAUDE.md §3): import only what is listed here.
"""

from worldnexus.modules.geo.service import alpha2_by_country_ids, country_ids_by_alpha2

__all__ = ["alpha2_by_country_ids", "country_ids_by_alpha2"]
