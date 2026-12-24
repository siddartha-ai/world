"""Reading values from an event's stored ``attributes``.

Attributes are provider JSON, so every value is type-checked and bounded here;
anything unexpected becomes None.
"""

import math
from typing import Final

MAX_TEXT: Final = 32


def number_or_none(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def integer_or_none(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value


def text_or_none(value: object) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    return value.strip()[:MAX_TEXT]
