"""The news topics and the rule that decides which articles belong to them (ADR-0044).

A topic is one of the web app's domain sections. An article is listed under a
topic only when both agree:

1. GDELT tagged it with one of the topic's Global Knowledge Graph themes, and
2. its headline contains one of the topic's words.

GDELT's themes alone are too broad (a football team called the Pirates is tagged
``MARITIME_PIRACY``) and a word alone is ambiguous ("storm" in a sports headline).
The theme and word that matched are stored with the article, so a reader can see
why it is listed. The rule sorts headlines; it never judges whether they are true.

The word lists are WorldNexus's own vocabulary, for English headlines.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Final


class Topic(StrEnum):
    GEOPOLITICS = "geopolitics"
    FINANCE = "finance"
    CYBER = "cyber"
    CLIMATE = "climate"
    MARITIME = "maritime"
    INFRASTRUCTURE = "infrastructure"
    TECHNOLOGY = "technology"


@dataclass(frozen=True, slots=True)
class TopicRule:
    themes: re.Pattern[str]
    words: re.Pattern[str]
    names: re.Pattern[str] | None


@dataclass(frozen=True, slots=True)
class TopicMatch:
    topic: Topic
    theme: str
    word: str


def _rule(themes: str, words: str, names: str | None = None) -> TopicRule:
    """``themes`` match the start of a theme code; ``words`` ignore case, ``names`` do not."""
    bounded = r"(?<!\w)(?:{})(?!\w)"
    return TopicRule(
        themes=re.compile(rf"(?:{themes})"),
        words=re.compile(bounded.format(words), re.IGNORECASE),
        names=re.compile(bounded.format(names)) if names else None,
    )


RULES: Final = MappingProxyType(
    {
        Topic.GEOPOLITICS: _rule(
            r"ARMEDCONFLICT|CEASEFIRE|SANCTIONS|PEACEKEEPING|TREASON|ELECTION|TERROR|MILITARY|PROTEST"
            r"|DIPLOM|NEGOTIATIONS|WB_2433_|WB_2462_|WB_2432_|EPU_CATS_NATIONAL_SECURITY",
            r"war|warfare|ceasefire|truce|peace (?:talks?|deal|plan|accord|agreement)|sanctions?|troops"
            r"|missiles?|air ?strikes?|drone (?:attacks?|strikes?)|invasion|embassy|ambassadors?"
            r"|diplomats?|diplomatic|diplomacy|foreign (?:minister|ministry|policy)|summit|treaty"
            r"|security council|coup|militants?|insurgents?|rebels?|elections?|referendum"
            r"|anti-government protests?|protesters",
            r"NATO|UN|United Nations|EU|Kremlin|Pentagon",
        ),
        Topic.FINANCE: _rule(
            r"ECON_|EPU_ECONOMY|WB_1920_|WB_318_|WB_1235_|WB_442_|WB_1104_",
            r"stocks|stock markets?|wall street|inflation|interest rates?|rate (?:cut|hike)s?"
            r"|central banks?|federal reserve|recession|bond (?:market|yields?)|treasury yields?"
            r"|currency|currencies|forex|bitcoin|crypto(?:currenc(?:y|ies))?|oil prices?|gold prices?"
            r"|budget deficit|economic growth|economy|sovereign debt|bankruptcy|quarterly earnings"
            r"|bank of (?:england|japan|canada|korea)|cost of living",
            r"GDP|ECB|IMF|RBI|Fed|IPO|Nasdaq|Dow|S&P 500|FTSE|Nikkei|Sensex|Nifty",
        ),
        Topic.CYBER: _rule(
            r"CYBER_ATTACK|WB_2457_|WB_133_|WB_66[79]_|WB_67[0-9]_|WB_2945_|ECON_IDENTITYTHEFT",
            r"cyber(?:[- ]?(?:attacks?|security|crime|criminals?|espionage|warfare|incident))?"
            r"|ransomware|malware|spyware|phishing|hacked|hackers?|hacking|hack"
            r"|data (?:breach(?:es)?|leaks?)|zero[- ]days?|software vulnerabilit(?:y|ies)"
            r"|vulnerabilit(?:y|ies)|botnet",
            r"DDoS|CVE-\d{4}-\d+|CISA",
        ),
        Topic.CLIMATE: _rule(
            r"NATURAL_DISASTER|CRISISLEX_O01_WEATHER|DISASTER_FIRE|ENV_CLIMATECHANGE|WB_567_|WB_579_"
            r"|UNGP_CLIMATE",
            r"earthquakes?|aftershocks?|tsunami|volcan(?:o|oes|ic)|wild ?fires?|bush ?fires?"
            r"|(?:flash )?flood(?:s|ing)?|landslides?|mudslides?|drought|hurricanes?|typhoons?"
            r"|cyclones?|(?:tropical|winter|ice|severe|snow|holiday) ?storms?|storms?|tornado(?:es)?"
            r"|blizzards?|heavy (?:rain|snow)|heat ?waves?|cold (?:wave|snap)|avalanches?"
            r"|climate change|global warming|severe weather|monsoon",
        ),
        Topic.MARITIME: _rule(
            r"MARITIME|WB_167_|WB_698_|ECON_TRADE|ECON_FREETRADE|WB_77[2-6]_|WB_2601_"
            r"|EPU_CATS_TRADE",
            r"ships|cargo ships?|container ships?|shipping|vessels?|oil tankers?|tankers?|seaports?"
            r"|port of|port authority|ports|ferr(?:y|ies)|coast ?guard|panama canal|houthis?|navy"
            r"|piracy|pirates attack|maritime|freight|tariffs?"
            r"|trade (?:deals?|war|talks|deficit|surplus|agreements?|disputes?)"
            r"|exports?|imports?|supply chains?",
            r"Suez|Hormuz|Red Sea|Black Sea|South China Sea|Baltic Sea|WTO",
        ),
        Topic.INFRASTRUCTURE: _rule(
            r"INFRASTRUCTURE|POWER_OUTAGE|WITHOUT_POWER|WITHOUT_ELECTRICITY|TRANSPORT|AIRPORT"
            r"|ECON_ELECTRICAL|WB_166_|WB_508_|WB_507_|WB_525_|WB_137_|DAM_B|BRIDGE_COLLAPSE",
            r"(?:power|water|electricity|telecom|internet) (?:outages?|cuts?|shortages?|suppl(?:y|ies))"
            r"|power (?:grid|plants?|lines?|failure)|blackouts?|without power|electricity(?: grid)?"
            r"|water mains?|boil water|(?:gas|oil) pipelines?|nuclear (?:plants?|power|reactors?)"
            r"|railways?|railroads?|rail (?:service|line|strike|network)|high-speed rail"
            r"|trains? (?:services?|crash|collision|cancell\w+|disruption)|derail\w*|subway"
            r"|airports?|flights? (?:cancel\w*|delay\w*|disrupt\w*)|bridge collapses?|dams?"
            r"|undersea cables?|infrastructure",
        ),
        Topic.TECHNOLOGY: _rule(
            r"WB_133_|WB_66[79]_|WB_376_|WB_2416_|TECH_|SOC_EMERGINGTECH|SOC_INNOVATION|SCIENCE",
            r"artificial intelligence|chatgpt|chatbots?|chipmakers?|semiconductors?|software"
            r"|smartphones?|robots?|robotics|quantum comput(?:er|ers|ing)|data cent(?:er|re)s?"
            r"|cloud computing|satellites?|rocket launch|space launch|big tech|tech"
            r"|service outage",
            r"AI|OpenAI|Anthropic|Google|Microsoft|Apple|Nvidia|NVIDIA|Meta|AWS|TSMC|Samsung|SpaceX"
            r"|NASA|5G|6G|iPhone|Android",
        ),
    }
)

# Paid notices and legal advertising that news sites carry beside their own reporting.
_NOTICE: Final = re.compile(
    r"law offices? of|class action|shareholder alert|investor alert|transaction in own shares"
    r"|net asset value|sponsored content|horoscope",
    re.IGNORECASE,
)


# " | NewsRadio 1170", " - Jowhar News Leader": the site's name, after a bar or a dash
# (hyphen, en dash U+2013 or em dash U+2014).
_SITE_SUFFIX: Final = re.compile(r"\s+[|\u2013\u2014-]\s+[^|\u2013\u2014]{1,60}$")
_MIN_HEADLINE_WORDS: Final = 4


def without_site_name(title: str) -> str:
    """The headline without the site's name at its end; a short one is kept whole."""
    while match := _SITE_SUFFIX.search(title):
        shorter = title[: match.start()]
        if len(shorter.split()) < _MIN_HEADLINE_WORDS:
            break
        title = shorter
    return title


def match_topics(title: str, themes: Sequence[str]) -> list[TopicMatch]:
    """The topics whose theme and headline rules both match, with what matched."""
    if _NOTICE.search(title):
        return []
    title = without_site_name(title)  # "- Crawford County Avalanche" is a newspaper
    found: list[TopicMatch] = []
    for topic, rule in RULES.items():
        word = rule.words.search(title) or (rule.names.search(title) if rule.names else None)
        if word is None:
            continue
        theme = next((t for t in themes if rule.themes.match(t)), None)
        if theme is None:
            theme = next((t for t in themes if rule.themes.search(t)), None)
        if theme is not None:
            found.append(TopicMatch(topic=topic, theme=theme[:200], word=word.group(0)[:80]))
    return found


__all__ = ["RULES", "Topic", "TopicMatch", "TopicRule", "match_topics", "without_site_name"]
