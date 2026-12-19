"""Scenarios module tables (ADR-0032). Private to the module.

``scenarios_scenario`` holds saved scenario runs: the parameters a person set,
the model version and its assumptions, and the results. They are hypothetical
model output, kept apart from source observations (ADR-0010): nothing here
references a source record or an event, and no other table reads it. Rows are
never updated; changing a scenario saves a new one.
"""

from typing import Any

from sqlalchemy import CheckConstraint, Index, Integer, String
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from worldnexus.db import Base, CreatedAtMixin, UUIDPrimaryKeyMixin
from worldnexus.db.types import non_blank


class Scenario(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "scenarios_scenario"

    name: Mapped[str] = mapped_column(String(120), nullable=False)
    notes: Mapped[str | None] = mapped_column(String(1000))
    model_key: Mapped[str] = mapped_column(String(64), nullable=False)
    model_version: Mapped[int] = mapped_column(Integer, nullable=False)
    # Any: JSON documents. model_spec is the model's parameters, metrics, assumptions and
    # formulas when the run was saved; inputs maps parameter -> {value, low, high}.
    model_spec: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    horizon: Mapped[int] = mapped_column(Integer, nullable=False)
    inputs: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    country_codes: Mapped[list[str]] = mapped_column(ARRAY(String(2)), nullable=False)
    industry: Mapped[str | None] = mapped_column(String(64))
    input_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    results: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    results_hash: Mapped[str] = mapped_column(String(64), nullable=False)

    __table_args__ = (
        CheckConstraint(non_blank("name"), name="name_not_blank"),
        CheckConstraint("model_version >= 1", name="model_version_positive"),
        CheckConstraint("horizon >= 1", name="horizon_positive"),
        CheckConstraint("cardinality(country_codes) <= 4", name="country_codes_count"),
        CheckConstraint("input_hash ~ '^[0-9a-f]{64}$'", name="input_hash_format"),
        CheckConstraint("results_hash ~ '^[0-9a-f]{64}$'", name="results_hash_format"),
        Index("ix_scenarios_scenario_created_at", "created_at"),
    )
