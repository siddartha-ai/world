"""The source-reported language of an event's report (ADR-0039)."""

from worldnexus.modules.events.read_service import original_language


def test_gdelt_translingual_attributes_become_the_original_language() -> None:
    out = original_language({"source_language": "es", "source_translation": "GDELT GT-SPA 1.0"})
    assert out is not None
    assert (out.language, out.language_name, out.translated_by) == (
        "es",
        "Spanish",
        "GDELT GT-SPA 1.0",
    )
    filipino = original_language({"source_language": "fil"})
    assert filipino is not None and filipino.language_name == "Filipino"


def test_no_or_invalid_language_gives_none() -> None:
    assert original_language({}) is None
    assert original_language({"source_language": None}) is None
    assert original_language({"source_language": "<b>es"}) is None
    assert original_language({"source_language": 3}) is None
