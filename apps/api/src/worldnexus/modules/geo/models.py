"""Geo module tables. Private to the module."""

from sqlalchemy import CheckConstraint, String
from sqlalchemy.orm import Mapped, mapped_column

from worldnexus.db import Base, TimestampMixin, UUIDPrimaryKeyMixin
from worldnexus.db.types import non_blank


class Country(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """An ISO 3166-1 country. Rows are loaded from a documented source, never typed in."""

    __tablename__ = "geo_country"

    iso_alpha2: Mapped[str] = mapped_column(String(2), nullable=False, unique=True)
    iso_alpha3: Mapped[str] = mapped_column(String(3), nullable=False, unique=True)
    iso_numeric: Mapped[str | None] = mapped_column(String(3), unique=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)

    __table_args__ = (
        CheckConstraint("iso_alpha2 ~ '^[A-Z]{2}$'", name="iso_alpha2_format"),
        CheckConstraint("iso_alpha3 ~ '^[A-Z]{3}$'", name="iso_alpha3_format"),
        CheckConstraint("iso_numeric ~ '^[0-9]{3}$'", name="iso_numeric_format"),
        CheckConstraint(non_blank("name"), name="name_not_blank"),
    )
