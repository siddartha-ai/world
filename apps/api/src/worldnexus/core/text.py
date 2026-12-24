"""Clean-up of text that comes from outside sources."""

import unicodedata
from typing import Final


def _c1_repairs() -> dict[int, str | None]:
    """U+0080-U+009F are never text: they are Windows-1252 bytes a source decoded wrongly."""
    repairs: dict[int, str | None] = {}
    for code in range(0x80, 0xA0):
        try:
            repairs[code] = bytes([code]).decode("cp1252")
        except UnicodeDecodeError:  # five bytes have no meaning in Windows-1252
            repairs[code] = None
    return repairs


_C1_REPAIRS: Final = _c1_repairs()


def clean_line(value: str) -> str:
    """``value`` on one line: wrongly decoded quotes and dashes repaired, other control
    characters dropped, and runs of whitespace collapsed."""
    repaired = " ".join(value.translate(_C1_REPAIRS).split())
    return "".join(char for char in repaired if unicodedata.category(char) != "Cc")
