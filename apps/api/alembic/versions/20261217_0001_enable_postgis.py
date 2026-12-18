"""Ensure the PostGIS extension is installed.

The docker init script also enables it, but databases not created by that
script (CI, managed hosting) rely on this migration.

Revision ID: 0001
Revises:
Create Date: 2026-12-17
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")


def downgrade() -> None:
    # Forward-only: dropping PostGIS would destroy every spatial column.
    pass
