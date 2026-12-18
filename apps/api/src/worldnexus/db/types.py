"""Reusable column types and CHECK-constraint expressions (ADR-0017)."""

from enum import StrEnum

from sqlalchemy import Enum as SAEnum


def text_enum[E: StrEnum](enum_cls: type[E], name: str) -> SAEnum:
    """A ``varchar`` column restricted by a named CHECK constraint to the enum's values.

    CHECK constraints instead of native PostgreSQL enums: adding or removing a
    value is a plain constraint swap in a migration, inside a transaction.
    """
    return SAEnum(
        enum_cls,
        name=name,
        native_enum=False,
        create_constraint=True,
        validate_strings=True,
        values_callable=lambda members: [member.value for member in members],
    )


def non_blank(column: str) -> str:
    """CHECK expression: the text has at least one non-space character."""
    return f"btrim({column}) <> ''"


def http_url(column: str) -> str:
    """CHECK expression: NULL or an absolute http(s) URL without whitespace."""
    return f"{column} IS NULL OR {column} ~ '^https?://[^[:space:]]+$'"


def unit_interval(column: str) -> str:
    """CHECK expression: NULL or a value in [0, 1]."""
    return f"{column} IS NULL OR ({column} >= 0 AND {column} <= 1)"
