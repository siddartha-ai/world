"""Scenario Lab.

- ``scenarios_scenario``: a saved, hypothetical scenario run: its name and
  notes, the model key and version with a snapshot of the model's parameters,
  assumptions and formulas, the horizon, every parameter's value and range,
  the countries and industry it is about, the results (best, base and worst
  cases and a sensitivity table) and SHA-256 hashes of the inputs and results.
  Rows are never updated, so there is no updated_at trigger.

See ADR-0032.

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-19 07:53:23.358161+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "scenarios_scenario",
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("notes", sa.String(length=1000), nullable=True),
        sa.Column("model_key", sa.String(length=64), nullable=False),
        sa.Column("model_version", sa.Integer(), nullable=False),
        sa.Column("model_spec", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("horizon", sa.Integer(), nullable=False),
        sa.Column("inputs", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("country_codes", postgresql.ARRAY(sa.String(length=2)), nullable=False),
        sa.Column("industry", sa.String(length=64), nullable=True),
        sa.Column("input_hash", sa.String(length=64), nullable=False),
        sa.Column("results", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("results_hash", sa.String(length=64), nullable=False),
        sa.Column("id", sa.UUID(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("btrim(name) <> ''", name=op.f("ck_scenarios_scenario_name_not_blank")),
        sa.CheckConstraint(
            "input_hash ~ '^[0-9a-f]{64}$'", name=op.f("ck_scenarios_scenario_input_hash_format")
        ),
        sa.CheckConstraint(
            "results_hash ~ '^[0-9a-f]{64}$'",
            name=op.f("ck_scenarios_scenario_results_hash_format"),
        ),
        sa.CheckConstraint(
            "cardinality(country_codes) <= 4",
            name=op.f("ck_scenarios_scenario_country_codes_count"),
        ),
        sa.CheckConstraint("horizon >= 1", name=op.f("ck_scenarios_scenario_horizon_positive")),
        sa.CheckConstraint(
            "model_version >= 1", name=op.f("ck_scenarios_scenario_model_version_positive")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_scenarios_scenario")),
    )
    op.create_index(
        "ix_scenarios_scenario_created_at", "scenarios_scenario", ["created_at"], unique=False
    )


def downgrade() -> None:
    op.drop_index("ix_scenarios_scenario_created_at", table_name="scenarios_scenario")
    op.drop_table("scenarios_scenario")
