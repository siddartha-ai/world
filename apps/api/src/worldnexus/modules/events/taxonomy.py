"""The canonical event taxonomy: ten top-level categories and their subcategories.

This is WorldNexus's own controlled vocabulary, not data about the world, so
it is defined in code and seeded into ``events_category`` by migration 0003.
``tests/integration/db/test_canonical_persistence.py`` checks that the
database rows and this module agree. Changing the taxonomy means a new
migration plus an update to docs/architecture/canonical-events.md.

Slugs are unique across the whole tree (``events_category.slug`` is unique),
lowercase and hyphenated.
"""

from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType


class CategoryCode(StrEnum):
    """Top-level event categories. The value is the ``events_category`` slug."""

    GEOPOLITICS = "geopolitics"
    NATURAL_DISASTER = "natural-disaster"
    WEATHER = "weather"
    FINANCE = "finance"
    CYBERSECURITY = "cybersecurity"
    TECHNOLOGY = "technology"
    ENERGY = "energy"
    MARITIME = "maritime"
    AVIATION = "aviation"
    INFRASTRUCTURE = "infrastructure"


@dataclass(frozen=True, slots=True)
class CategoryDefinition:
    code: CategoryCode
    name: str
    description: str
    # Subcategory slug -> display name.
    subcategories: MappingProxyType[str, str]


def _define(
    code: CategoryCode, name: str, description: str, subcategories: dict[str, str]
) -> CategoryDefinition:
    return CategoryDefinition(code, name, description, MappingProxyType(subcategories))


TAXONOMY: MappingProxyType[CategoryCode, CategoryDefinition] = MappingProxyType(
    {
        definition.code: definition
        for definition in (
            _define(
                CategoryCode.GEOPOLITICS,
                "Geopolitics",
                "Conflict, political violence, elections, diplomacy and sanctions.",
                {
                    "armed-conflict": "Armed conflict",
                    "terrorism": "Terrorism",
                    "civil-unrest": "Civil unrest",
                    "election": "Election",
                    "diplomacy": "Diplomacy",
                    "sanctions": "Sanctions",
                },
            ),
            _define(
                CategoryCode.NATURAL_DISASTER,
                "Natural disasters",
                "Geophysical and hydrological hazards and their impacts.",
                {
                    "earthquake": "Earthquake",
                    "volcanic-eruption": "Volcanic eruption",
                    "tsunami": "Tsunami",
                    "wildfire": "Wildfire",
                    "flood": "Flood",
                    "landslide": "Landslide",
                    "drought": "Drought",
                },
            ),
            _define(
                CategoryCode.WEATHER,
                "Weather",
                "Meteorological events and official weather warnings.",
                {
                    "tropical-cyclone": "Tropical cyclone",
                    "severe-thunderstorm": "Severe thunderstorm",
                    "tornado": "Tornado",
                    "winter-storm": "Winter storm",
                    "extreme-heat": "Extreme heat",
                    "extreme-cold": "Extreme cold",
                    "heavy-precipitation": "Heavy precipitation",
                },
            ),
            _define(
                CategoryCode.FINANCE,
                "Finance",
                "Markets, monetary policy, economic releases and corporate events.",
                {
                    "market-movement": "Market movement",
                    "monetary-policy": "Monetary policy",
                    "economic-indicator": "Economic indicator",
                    "corporate-action": "Corporate action",
                    "sovereign-debt": "Sovereign debt",
                },
            ),
            _define(
                CategoryCode.CYBERSECURITY,
                "Cybersecurity",
                "Vulnerabilities, breaches and attacks on computer systems.",
                {
                    "vulnerability": "Vulnerability",
                    "data-breach": "Data breach",
                    "ransomware": "Ransomware",
                    "malware": "Malware",
                    "ddos": "Denial of service",
                },
            ),
            _define(
                CategoryCode.TECHNOLOGY,
                "Technology",
                "Technology services, products, regulation and space launches.",
                {
                    "service-outage": "Service outage",
                    "product-launch": "Product launch",
                    "tech-regulation": "Technology regulation",
                    "space-launch": "Space launch",
                },
            ),
            _define(
                CategoryCode.ENERGY,
                "Energy",
                "Power grids, fuel supply and energy facilities.",
                {
                    "power-outage": "Power outage",
                    "fuel-supply-disruption": "Fuel supply disruption",
                    "energy-facility-incident": "Energy facility incident",
                    "nuclear-incident": "Nuclear incident",
                },
            ),
            _define(
                CategoryCode.MARITIME,
                "Maritime",
                "Ships, ports, shipping routes and incidents at sea.",
                {
                    "vessel-incident": "Vessel incident",
                    "piracy": "Piracy",
                    "port-disruption": "Port disruption",
                    "shipping-route-disruption": "Shipping route disruption",
                    "oil-spill": "Oil spill",
                },
            ),
            _define(
                CategoryCode.AVIATION,
                "Aviation",
                "Aircraft, airports and airspace.",
                {
                    "aircraft-accident": "Aircraft accident",
                    "aircraft-incident": "Aircraft incident",
                    "airspace-restriction": "Airspace restriction",
                    "airport-disruption": "Airport disruption",
                },
            ),
            _define(
                CategoryCode.INFRASTRUCTURE,
                "Infrastructure",
                "Transport, telecommunications, water and built structures.",
                {
                    "transport-disruption": "Transport disruption",
                    "telecom-outage": "Telecommunications outage",
                    "water-supply-disruption": "Water supply disruption",
                    "structural-failure": "Structural failure",
                    "industrial-accident": "Industrial accident",
                },
            ),
        )
    }
)


def subcategories_of(category: CategoryCode) -> frozenset[str]:
    return frozenset(TAXONOMY[category].subcategories)


def category_of_subcategory(subcategory: str) -> CategoryCode | None:
    """The top-level category that owns ``subcategory``, or None if it is not in the taxonomy."""
    for definition in TAXONOMY.values():
        if subcategory in definition.subcategories:
            return definition.code
    return None
