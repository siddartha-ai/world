"""Deterministic event classification by keyword rules over the event taxonomy.

Each subcategory of the canonical taxonomy (``events.TAXONOMY``) has a list of
English cue patterns. A text's score for a subcategory is the number of
distinct cues found; the best-scoring subcategory wins, and its category with
it. Ties between categories, or a single weak cue, make the result
*uncertain*; no cue at all gives no category rather than a guess.

The rules are versioned (``RULES_VERSION``): change a cue, bump the version.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from functools import cache
from typing import Final

from worldnexus.modules.events import TAXONOMY

RULES_VERSION: Final = "c1"

# subcategory slug -> cue regexes (matched case-insensitively on word boundaries).
CUES: Final[Mapping[str, tuple[str, ...]]] = {
    # geopolitics
    "armed-conflict": (r"air ?strikes?", r"shelling", r"artillery", r"missile (attack|strike)s?",
                       r"troops", r"offensive", r"clash(es|ed)?", r"ceasefire", r"insurgents?",
                       r"militants?", r"rebels?", r"armed forces", r"drone attacks?", r"war"),
    "terrorism": (r"terror(ist|ism)?", r"suicide bomb(er|ing)", r"car bomb", r"extremists?",
                  r"hostages?", r"bombing"),
    "civil-unrest": (r"protests?", r"protesters?", r"demonstrat(ion|ions|ors)", r"riots?",
                     r"rioting", r"unrest", r"strikers?", r"general strike", r"tear gas",
                     r"curfew"),
    "election": (r"elections?", r"electoral", r"ballots?", r"voters?", r"polling stations?",
                 r"referendum", r"candidates?", r"runoff", r"vote count"),
    "diplomacy": (r"summit", r"diplomat(s|ic)?", r"talks with", r"bilateral", r"ambassadors?",
                  r"foreign minister", r"peace talks", r"treaty", r"state visit"),
    "sanctions": (r"sanctions?", r"embargo", r"asset freeze", r"export controls?",
                  r"blacklist(ed)?"),
    # natural disasters
    "earthquake": (r"earthquakes?", r"quake", r"tremors?", r"seismic", r"magnitude \d",
                   r"\bm ?\d\.\d\b", r"aftershocks?", r"epicent(er|re)"),
    "volcanic-eruption": (r"volcan(o|oes|ic)", r"eruption", r"erupt(s|ed|ing)?", r"lava",
                          r"ash plume"),
    "tsunami": (r"tsunamis?", r"tidal wave"),
    "wildfire": (r"wildfires?", r"bushfires?", r"forest fires?", r"brush fire", r"blaze"),
    "flood": (r"floods?", r"flooding", r"flash flood", r"inundat(ed|ion)", r"overflow(ed|ing)"),
    "landslide": (r"landslides?", r"mudslides?", r"rockslides?", r"avalanche"),
    "drought": (r"drought", r"water shortage", r"dry spell"),
    # weather
    "tropical-cyclone": (r"hurricanes?", r"typhoons?", r"cyclones?", r"tropical storm",
                         r"tropical depression"),
    "severe-thunderstorm": (r"thunderstorms?", r"hailstorm", r"\bhail\b", r"lightning",
                            r"severe storms?"),
    "tornado": (r"tornado(es)?", r"twister", r"funnel cloud"),
    "winter-storm": (r"blizzard", r"snowstorm", r"winter storm", r"heavy snow", r"ice storm",
                     r"freezing rain"),
    "extreme-heat": (r"heat ?wave", r"extreme heat", r"record (high )?temperatures?",
                     r"heatstroke"),
    "extreme-cold": (r"cold wave", r"cold snap", r"extreme cold", r"frost", r"freezing temperatures"),
    "heavy-precipitation": (r"heavy rain(fall)?", r"torrential rain", r"downpours?",
                            r"precipitation", r"monsoon"),
    # finance
    "market-movement": (r"stocks?", r"shares", r"index (fell|rose|dropped|jumped)", r"sell-?off",
                        r"rall(y|ied)", r"stock market", r"bond yields?", r"currency",
                        r"oil prices?", r"plunged?", r"surged?"),
    "monetary-policy": (r"interest rates?", r"central bank", r"rate (hike|cut)s?",
                        r"federal reserve", r"monetary policy", r"basis points"),
    "economic-indicator": (r"inflation", r"\bgdp\b", r"unemployment", r"jobs report",
                           r"consumer prices", r"trade deficit", r"economic growth"),
    "corporate-action": (r"merger", r"acquisitions?", r"acquire[sd]?", r"takeover", r"\bipo\b",
                         r"layoffs?", r"bankruptcy", r"earnings", r"quarterly results"),
    "sovereign-debt": (r"sovereign debt", r"default(ed)? on", r"debt restructuring",
                       r"credit rating", r"downgrade[sd]?", r"bailout", r"\bimf\b"),
    # cybersecurity
    "vulnerability": (r"vulnerabilit(y|ies)", r"\bcve-\d{4}-\d+", r"zero-?day", r"security flaw",
                      r"\bpatch(ed|es)?\b", r"exploit(ed|s)?"),
    "data-breach": (r"data breach", r"breach(ed)?", r"leak(ed)? data", r"personal data",
                    r"records exposed", r"stolen data"),
    "ransomware": (r"ransomware", r"ransom demand", r"encrypted (files|systems)"),
    "malware": (r"malware", r"trojan", r"spyware", r"botnet", r"phishing", r"virus"),
    "ddos": (r"\bddos\b", r"denial[- ]of[- ]service"),
    # technology
    "service-outage": (r"outage", r"service disruption", r"went down", r"is down", r"downtime"),
    "product-launch": (r"launch(es|ed)? (a |its |the )?new", r"unveil(s|ed)", r"released? (a|its) new"),
    "tech-regulation": (r"antitrust", r"\bai act\b", r"regulators?", r"data protection law",
                        r"privacy law", r"fined? .{0,40}(million|billion)"),
    "space-launch": (r"rocket", r"lift-?off", r"satellites?", r"spacecraft", r"launch pad",
                     r"orbit"),
    # energy
    "power-outage": (r"power outage", r"blackouts?", r"power cut", r"without (power|electricity)",
                     r"grid failure", r"load shedding"),
    "fuel-supply-disruption": (r"fuel shortage", r"gas shortage", r"pipeline (shut|halt)",
                               r"refinery (shut|outage)", r"fuel supply"),
    "energy-facility-incident": (r"refinery (fire|explosion)", r"pipeline (explosion|leak|rupture)",
                                 r"power plant (fire|explosion)", r"gas explosion"),
    "nuclear-incident": (r"nuclear (plant|reactor|incident|accident)", r"radiation (leak|levels)",
                         r"radioactive"),
    # maritime
    "vessel-incident": (r"vessel", r"ship ?wreck", r"capsiz(e|ed)", r"ran aground", r"collision at sea",
                        r"cargo ship", r"tanker", r"ferry"),
    "piracy": (r"pira(cy|tes)", r"hijack(ed)? (ship|vessel|tanker)", r"boarded by armed"),
    "port-disruption": (r"port (closure|closed|congestion|strike)", r"dock(workers|ers) strike"),
    "shipping-route-disruption": (r"strait", r"suez canal", r"panama canal", r"shipping lane",
                                  r"shipping route", r"red sea"),
    "oil-spill": (r"oil spill", r"oil slick", r"spilled oil"),
    # aviation
    "aircraft-accident": (r"plane crash", r"crash(ed)? (shortly )?after take-?off", r"air crash",
                          r"aircraft crash(ed)?", r"helicopter crash"),
    "aircraft-incident": (r"emergency landing", r"turbulence", r"engine failure", r"diverted flight",
                          r"near miss"),
    "airspace-restriction": (r"airspace (closed|closure|restriction)", r"no-fly zone",
                             r"flight ban"),
    "airport-disruption": (r"airport (closed|closure|chaos|delays)", r"flights? (cancelled|canceled|grounded)",
                           r"runway closed"),
}  # fmt: skip

# Category-level cues used when no subcategory cue matches.
CATEGORY_CUES: Final[Mapping[str, tuple[str, ...]]] = {
    "geopolitics": (r"government", r"military", r"minister", r"president", r"parliament"),
    "natural-disaster": (r"natural disaster", r"disaster"),
    "weather": (r"weather", r"forecast", r"storm"),
    "finance": (r"market", r"economy", r"economic", r"bank"),
    "cybersecurity": (r"cyber ?attack", r"hackers?", r"cybersecurity", r"hacked"),
    "technology": (r"technology", r"software", r"tech company"),
    "energy": (r"energy", r"electricity", r"power grid"),
    "maritime": (r"maritime", r"shipping", r"at sea"),
    "aviation": (r"aviation", r"airline", r"aircraft", r"flight"),
    "infrastructure": (r"bridge collapse", r"infrastructure", r"dam (failure|collapse)", r"water supply"),
}  # fmt: skip


@dataclass(frozen=True, slots=True)
class RuleClassification:
    category: str | None
    subcategory: str | None
    confidence: Decimal
    uncertain: bool
    matched: tuple[str, ...]
    runner_up: str | None
    rationale: str


@cache
def _subcategory_parent() -> dict[str, str]:
    return {sub: str(code) for code, d in TAXONOMY.items() for sub in d.subcategories}


@cache
def _compiled(cues: tuple[str, ...]) -> tuple[re.Pattern[str], ...]:
    return tuple(re.compile(rf"(?<![\w-]){cue}(?![\w-])", re.IGNORECASE) for cue in cues)


def _hits(text: str, cues: tuple[str, ...]) -> list[str]:
    found: list[str] = []
    for pattern in _compiled(cues):
        match = pattern.search(text)
        if match:
            found.append(match.group(0).lower())
    return found


def classify_by_rules(text: str) -> RuleClassification:
    """Classify ``text`` into the taxonomy by cue counts. Pure and deterministic."""
    parents = _subcategory_parent()
    scores: list[tuple[int, str, list[str]]] = []
    for sub, cues in CUES.items():
        hits = _hits(text, cues)
        if hits:
            scores.append((len(set(hits)), sub, hits))
    if scores:
        scores.sort(key=lambda s: (-s[0], s[1]))
        best_score, best, hits = scores[0]
        runner = scores[1] if len(scores) > 1 else None
        category = parents[best]
        tie_other_category = (
            runner is not None and runner[0] == best_score and parents[runner[1]] != category
        )
        tie_same_category = (
            runner is not None and runner[0] == best_score and not tie_other_category
        )
        uncertain = tie_other_category or tie_same_category or best_score == 1
        confidence = Decimal(min(0.9, 0.45 + 0.15 * best_score)).quantize(Decimal("0.0001"))
        if tie_other_category:
            confidence = Decimal("0.3500")
        subcategory = None if tie_same_category else best
        why = f"{best_score} cue(s) for {best}: {', '.join(sorted(set(hits)))}"
        if runner is not None and runner[0] == best_score:
            why += f"; tied with {runner[1]}"
        return RuleClassification(
            category=None if tie_other_category else category,
            subcategory=None if tie_other_category else subcategory,
            confidence=confidence,
            uncertain=uncertain,
            matched=tuple(sorted(set(hits))),
            runner_up=runner[1] if runner else None,
            rationale=why,
        )
    category_scores: list[tuple[int, str, list[str]]] = []
    for category, cues in CATEGORY_CUES.items():
        hits = _hits(text, cues)
        if hits:
            category_scores.append((len(set(hits)), category, hits))
    if category_scores:
        category_scores.sort(key=lambda s: (-s[0], s[1]))
        score, category, hits = category_scores[0]
        tie = len(category_scores) > 1 and category_scores[1][0] == score
        return RuleClassification(
            category=None if tie else category,
            subcategory=None,
            confidence=Decimal("0.3000"),
            uncertain=True,
            matched=tuple(sorted(set(hits))),
            runner_up=category_scores[1][1] if len(category_scores) > 1 else None,
            rationale=f"only general cue(s) for {category}: {', '.join(sorted(set(hits)))}"
            + ("; tied with another category" if tie else ""),
        )
    return RuleClassification(
        category=None,
        subcategory=None,
        confidence=Decimal(0),
        uncertain=True,
        matched=(),
        runner_up=None,
        rationale="no category cue found",
    )


__all__ = ["CUES", "RULES_VERSION", "RuleClassification", "classify_by_rules"]
