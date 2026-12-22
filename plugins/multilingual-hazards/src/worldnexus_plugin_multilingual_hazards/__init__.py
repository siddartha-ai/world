"""Example WorldNexus plugin: multilingual natural-hazard suggestions (ADR-0038).

WorldNexus's built-in keyword rules are English. This plugin recognises a
short, reviewed list of hazard words in Spanish, Portuguese, French, German,
Italian and Indonesian and suggests a ``natural-disaster`` subcategory. The
server records every suggestion and uses one only when nothing else
classified the text, marked uncertain.

It also contributes a map layer, "Severe natural disasters", and a briefing
tool that points out several hazards of one kind in one country. It needs no
network access, no credentials and no data: three permissions, nothing more.

Configuration (optional): ``PLUGIN_MULTILINGUAL_HAZARDS_MIN_MATCHES`` is the
number of hazard words a text must contain before a suggestion is made
(default 1).
"""

import re
import unicodedata
from collections import Counter
from typing import Final

from pydantic import Field
from worldnexus.plugins import (
    MAX_TOOL_FINDINGS,
    BriefingToolInput,
    CategorySuggestion,
    ClassifierInput,
    Contributions,
    Finding,
    LayerSpec,
    Permission,
    Plugin,
    PluginManifest,
    PluginSettings,
    ToolEvent,
)

__version__ = "0.1.0"


def fold(text: str) -> str:
    """Lower case without accents, so "Erupción" and "erupcion" match alike."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


# Subcategory -> words and phrases, written as they appear in text (folded on load).
# Languages: es Spanish, pt Portuguese, fr French, de German, it Italian, id Indonesian.
TERMS: Final[dict[str, tuple[str, ...]]] = {
    "earthquake": (
        "terremoto", "terremotos", "sismo", "sismos",  # es, pt, it
        "séisme", "séismes", "tremblement de terre",  # fr
        "erdbeben",  # de
        "gempa", "gempa bumi",  # id
    ),
    "volcanic-eruption": (
        "erupción volcánica", "erupção vulcânica", "éruption volcanique",  # es, pt, fr
        "vulkanausbruch", "eruzione vulcanica",  # de, it
        "letusan gunung", "erupsi gunung",  # id
    ),
    "tsunami": ("tsunami", "maremoto", "raz-de-marée"),  # all, es/pt/it, fr
    "landslide": (
        "deslizamiento de tierra", "deslizamento de terra",  # es, pt
        "glissement de terrain", "erdrutsch", "frana",  # fr, de, it
        "tanah longsor",  # id
    ),
    "flood": (
        "inundación", "inundaciones", "inundação", "inundações", "enchente",  # es, pt
        "inondation", "inondations",  # fr
        "hochwasser", "überschwemmung",  # de
        "alluvione", "banjir",  # it, id
    ),
    "wildfire": (
        "incendio forestal", "incendios forestales",  # es
        "incêndio florestal", "incêndios florestais",  # pt
        "incendie de forêt", "feu de forêt", "feux de forêt",  # fr
        "waldbrand", "waldbrände", "incendio boschivo", "kebakaran hutan",  # de, it, id
    ),
    "drought": ("sequía", "sécheresse", "dürre", "siccità", "kekeringan"),  # es fr de it id
}  # fmt: skip

_PATTERNS: Final = {
    subcategory: re.compile(
        r"(?<!\w)("
        + "|".join(re.escape(fold(t)) for t in sorted(terms, key=len, reverse=True))
        + r")(?!\w)"
    )
    for subcategory, terms in TERMS.items()
}


def find_hazard_terms(text: str) -> Counter[str]:
    """How many hazard words of each subcategory appear in ``text``."""
    folded = fold(text)
    return Counter(
        {sub: n for sub, pattern in _PATTERNS.items() if (n := len(pattern.findall(folded)))}
    )


class HazardSettings(PluginSettings):
    min_matches: int = Field(default=1, ge=1, le=10)


class HazardTermClassifier:
    name = "hazard-terms"
    version = "1"

    def __init__(self, min_matches: int = 1) -> None:
        self.min_matches = min_matches

    def classify(self, item: ClassifierInput) -> CategorySuggestion | None:
        found = find_hazard_terms(item.text)
        if not found:
            return None
        ranked = found.most_common()
        top, count = ranked[0]
        if count < self.min_matches:
            return None
        if len(ranked) > 1 and ranked[1][1] == count:
            return None  # two hazards equally named: not guessed
        return CategorySuggestion(
            category="natural-disaster",
            subcategory=top,
            confidence=0.55 if count == 1 else 0.7,
            rationale=f"{count} {top} term(s) in non-English text",
        )


SEVERE_HAZARDS = LayerSpec(
    id="severe-natural-disasters",
    title="Severe natural disasters",
    description="Natural-disaster events whose source reports severe or extreme severity.",
    categories=("natural-disaster",),
    severities=("severe", "extreme"),
)


class RepeatedHazards:
    """Points out a country with several listed events of one hazard. A count, not a cause."""

    name = "repeated-hazards"
    version = "1"
    title = "Repeated hazards"
    minimum = 3

    def analyze(self, briefing: BriefingToolInput) -> list[Finding]:
        groups: dict[tuple[str, str], list[ToolEvent]] = {}
        for event in briefing.events:
            if event.category == "natural-disaster" and event.subcategory:
                for country in event.country_codes:
                    groups.setdefault((event.subcategory, country), []).append(event)
        repeated = sorted(
            (item for item in groups.items() if len(item[1]) >= self.minimum),
            key=lambda item: (-len(item[1]), item[0]),
        )
        return [
            Finding(
                text=(
                    f"{len(events)} separate {subcategory.replace('-', ' ')} events in {country}"
                    " in this briefing. This counts reports; it does not say they are connected."
                ),
                event_ids=tuple(event.id for event in events),
            )
            for (subcategory, country), events in repeated[:MAX_TOOL_FINDINGS]
        ]


def contribute(settings: PluginSettings) -> Contributions:
    min_matches = settings.min_matches if isinstance(settings, HazardSettings) else 1
    return Contributions(
        classifiers=(HazardTermClassifier(min_matches),),
        layers=(SEVERE_HAZARDS,),
        tools=(RepeatedHazards(),),
    )


PLUGIN = Plugin(
    manifest=PluginManifest(
        id="multilingual-hazards",
        name="Multilingual hazards",
        version=__version__,
        description=(
            "Suggests natural-disaster subcategories for Spanish, Portuguese, French, German,"
            " Italian and Indonesian text, adds a severe natural disasters map layer and points"
            " out repeated hazards in briefings."
        ),
        authors=("The WorldNexus Authors",),
        license="Apache-2.0",
        homepage="https://github.com/siddartha-ai/world/tree/main/plugins/multilingual-hazards",
        api_version="1.1",
        permissions=frozenset(
            {Permission.CLASSIFY_TEXT, Permission.DEFINE_LAYERS, Permission.ANALYZE_EVENTS}
        ),
    ),
    settings_model=HazardSettings,
    contribute=contribute,
)

__all__ = ["PLUGIN", "TERMS", "HazardSettings", "HazardTermClassifier", "find_hazard_terms"]
