"""Language identification for source text. Pure functions, no I/O, no model.

Two signals, both explainable (ADR-0039):

- **script**: text written mostly in one non-Latin script names its language
  directly where the script belongs to one language (Hangul is Korean, Greek
  is Greek). Scripts shared by many languages give an undetermined tag with
  the script subtag (``und-Arab``, ``und-Cyrl``) rather than a guess. Russian
  and Ukrainian are named only by letters or words that neither the other nor
  Bulgarian, Belarusian, Serbian or Macedonian uses; a letter outside both
  alphabets (such as Kazakh ``қ``) leaves the language undetermined.
- **function words**: Latin-script text is scored against short lists of
  frequent function words in the supported languages. Only words that belong
  to several lists count for each of them in part, so "de" (Spanish, French,
  Portuguese) adds a third to each and decides nothing on its own.

Short text without signal is ``und`` (undetermined): a title of four proper
nouns has no language this module can see, and it never guesses one.
"""

import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from decimal import Decimal
from functools import cache
from types import MappingProxyType
from typing import Final, Literal

import pycountry

MAX_CHARS: Final = 5_000
UNDETERMINED: Final = "und"
MIN_CONFIDENCE: Final = Decimal("0.50")

LanguageMethod = Literal["script", "function_words", "none"]


def _words(text: str) -> frozenset[str]:
    return frozenset(text.split())


# Latin-script languages scored by function words: English plus the selected
# additional languages (ADR-0039). Each list is the language's own frequent
# words; a word in n lists adds 1/n to each.
FUNCTION_WORDS: Final = MappingProxyType(
    {
        "en": _words(
            "the of and to in is was were that for on with by from at as has have had said "
            "after this it are be been which its their near will"
        ),
        "es": _words(
            "el los las del y en que por con para una es fue al se su sus como más tras sobre "
            "entre este esta según ha han dijo también pero desde"
        ),
        "fr": _words(
            "le les des du et est une dans pour sur au aux avec par qui ce cette été ont sont "
            "selon après mais il elle ses son plus en que"
        ),
        "de": _words(
            "der die das und ist den dem des ein eine einer mit von zu im auf für nicht sich "
            "nach bei wurde wurden sind hat haben auch aus über am"
        ),
        "pt": _words(
            "o os as da do das dos e em um uma no na nos nas para com não foi são pelo pela ao "
            "à mais mas segundo após também sobre entre que"
        ),
        "it": _words(
            "il lo gli della delle del di e che per con una sono è nel nella alla degli dal "
            "dalla anche dopo ha non più secondo tra questo questa"
        ),
        "id": _words(
            "yang dan di dari ini itu dengan untuk pada dalam tidak akan oleh ke juga telah "
            "sudah adalah karena tersebut mereka kata bahwa para sebagai setelah menurut atau "
            "bisa saat"
        ),
    }
)
SUPPORTED_LANGUAGES: Final = tuple(FUNCTION_WORDS)

# Scripts that name one language. Scripts not listed here give und-<Script>.
_SCRIPT_LANGUAGE: Final = MappingProxyType(
    {
        "Hang": "ko",
        "Jpan": "ja",
        "Thai": "th",
        "Grek": "el",
        "Hebr": "he",
        "Geor": "ka",
        "Armn": "hy",
        "Beng": "bn",
        "Taml": "ta",
        "Telu": "te",
        "Gujr": "gu",
        "Knda": "kn",
        "Mlym": "ml",
        "Sinh": "si",
        "Khmr": "km",
        "Laoo": "lo",
        "Mymr": "my",
        "Ethi": "am",
    }
)
# Unicode character-name prefixes -> ISO 15924 script codes.
_SCRIPT_PREFIXES: Final = (
    ("LATIN", "Latn"),
    ("CYRILLIC", "Cyrl"),
    ("GREEK", "Grek"),
    ("ARABIC", "Arab"),
    ("HEBREW", "Hebr"),
    ("HANGUL", "Hang"),
    ("HIRAGANA", "Jpan"),
    ("KATAKANA", "Jpan"),
    ("CJK", "Hani"),
    ("THAI", "Thai"),
    ("DEVANAGARI", "Deva"),
    ("BENGALI", "Beng"),
    ("GEORGIAN", "Geor"),
    ("ARMENIAN", "Armn"),
    ("TAMIL", "Taml"),
    ("TELUGU", "Telu"),
    ("GUJARATI", "Gujr"),
    ("KANNADA", "Knda"),
    ("MALAYALAM", "Mlym"),
    ("SINHALA", "Sinh"),
    ("KHMER", "Khmr"),
    ("LAO", "Laoo"),
    ("MYANMAR", "Mymr"),
    ("ETHIOPIC", "Ethi"),
)
_UKRAINIAN_ONLY: Final = frozenset("іїєґІЇЄҐ")
# Not ъ: Bulgarian uses it far more than Russian.
_RUSSIAN_ONLY: Final = frozenset("ыэёЫЭЁ")
_RUSSIAN_UKRAINIAN: Final = frozenset("абвгдежзийклмнопрстуфхцчшщьюя") | {
    c.lower() for c in _UKRAINIAN_ONLY | _RUSSIAN_ONLY | {"ъ"}
}
# For text without a deciding letter: words the other Cyrillic languages do not share.
_CYRILLIC_WORDS: Final = MappingProxyType(
    {
        "ru": _words("что это также был его если уже чтобы"),
        "uk": _words("й що це також був його якщо вже після щоб від"),
    }
)
_WORD: Final = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)?")


@dataclass(frozen=True, slots=True)
class LanguageGuess:
    """A BCP 47 tag (``en``, ``es``, ``und``, ``und-Cyrl``) and how it was found."""

    tag: str
    confidence: Decimal  # 0 for und
    method: LanguageMethod
    script: str | None  # ISO 15924 code of the dominant script, None without letters

    @property
    def determined(self) -> bool:
        return not self.tag.startswith(UNDETERMINED)


@cache
def _script(char: str) -> str | None:
    try:
        name = unicodedata.name(char)
    except ValueError:
        return None
    for prefix, code in _SCRIPT_PREFIXES:
        if name.startswith(prefix):
            return code
    return "Zyyy"  # another script: counted, never named


@cache
def _word_weights() -> dict[str, dict[str, float]]:
    """Language -> word -> weight, 1/n for a word in n lists."""
    counts = Counter(word for words in FUNCTION_WORDS.values() for word in words)
    return {
        language: {word: 1 / counts[word] for word in words}
        for language, words in FUNCTION_WORDS.items()
    }


def _score(words: list[str], weights: dict[str, dict[str, float]], script: str) -> LanguageGuess:
    hits = {lang: sum(vocab.get(w, 0.0) for w in words) for lang, vocab in weights.items()}
    ranked = sorted(hits.items(), key=lambda item: (-item[1], item[0]))
    (best, best_hits), (_, second_hits) = ranked[0], ranked[1]
    if best_hits == 0:
        return _undetermined(script)
    margin = best_hits / (best_hits + second_hits)
    strength = min(1.0, best_hits / 3)
    confidence = Decimal(str(round(min(margin * strength, 0.99), 2)))
    if confidence < MIN_CONFIDENCE:
        return _undetermined(script)
    return LanguageGuess(best, confidence, "function_words", script)


def _undetermined(script: str | None) -> LanguageGuess:
    tag = f"{UNDETERMINED}-{script}" if script and script not in {"Latn", "Zyyy"} else UNDETERMINED
    return LanguageGuess(tag, Decimal("0"), "none", script)


def _by_script(text: str, script: str, share: float) -> LanguageGuess:
    confidence = Decimal(str(round(min(share, 0.99), 2)))
    if script == "Hani" and any(_script(c) == "Jpan" for c in text):
        return LanguageGuess("ja", confidence, "script", "Jpan")
    if script == "Cyrl":
        letters = {c for c in text if _script(c) == "Cyrl"}
        if {c.lower() for c in letters} - _RUSSIAN_UKRAINIAN:
            return _undetermined(script)
        uk, ru = bool(letters & _UKRAINIAN_ONLY), bool(letters & _RUSSIAN_ONLY)
        if uk and ru:  # Belarusian, or text in two languages
            return _undetermined(script)
        if uk or ru:
            return LanguageGuess("uk" if uk else "ru", confidence, "script", script)
        words = [w.casefold() for w in _WORD.findall(text)]
        weights = {lang: dict.fromkeys(vocab, 2.0) for lang, vocab in _CYRILLIC_WORDS.items()}
        return _score(words, weights, script)
    language = _SCRIPT_LANGUAGE.get(script)
    if language is None:
        return _undetermined(script)
    return LanguageGuess(language, confidence, "script", script)


def _by_function_words(text: str) -> LanguageGuess:
    words = [w.casefold() for w in _WORD.findall(text)]
    return _score(words, _word_weights(), "Latn")


def identify_language(text: str) -> LanguageGuess:
    """The language of ``text`` when its script or function words show it, else ``und``."""
    sample = text[:MAX_CHARS]
    scripts = Counter(s for c in sample if c.isalpha() and (s := _script(c)) is not None)
    total = sum(scripts.values())
    if total < 3:
        return _undetermined(None)
    # Japanese text mixes kana and kanji: count them as one script.
    if scripts["Jpan"]:
        scripts["Jpan"] += scripts.pop("Hani", 0)
    script, count = scripts.most_common(1)[0]
    if script == "Latn":
        return _by_function_words(sample)
    share = count / total
    if share < 0.6:
        return _undetermined(None)
    return _by_script(sample, script, share)


def language_name(tag: str) -> str | None:
    """English name of a BCP 47 tag's language (``es`` -> Spanish); None for ``und``."""
    primary = tag.split("-", 1)[0].lower()
    if primary == UNDETERMINED or not primary.isalpha():
        return None
    found = (
        pycountry.languages.get(alpha_2=primary)
        if len(primary) == 2
        else pycountry.languages.get(alpha_3=primary)
    )
    name = getattr(found, "name", None) if found is not None else None
    return str(name) if name else None


__all__ = [
    "FUNCTION_WORDS",
    "SUPPORTED_LANGUAGES",
    "UNDETERMINED",
    "LanguageGuess",
    "identify_language",
    "language_name",
]
