"""Schema conventions checked on the model metadata, without a database."""

import pytest
from geoalchemy2 import Geography
from sqlalchemy import (
    Column,
    DateTime,
    DefaultClause,
    ForeignKeyConstraint,
    PrimaryKeyConstraint,
    Table,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID

from worldnexus.db.spatial import geography_point, validate_lat_lon
from worldnexus.schema import metadata

MODULES = ("identity", "geo", "sources", "events", "analysis", "scenarios", "news")
# ADR-0002 + ADR-0017: cross-module foreign keys may only point into the spine.
SPINE = {"events", "geo", "sources"}
# JSONB is reserved for genuinely variable structure (ADR-0017).
ALLOWED_JSONB = {
    ("sources_source_record", "payload"),
    ("sources_source_record", "validation_errors"),
    ("events_event", "attributes"),
    ("sources_ingestion_run", "stats"),  # per-run counters (ADR-0020)
    # Rationale and measured signals, whose shape differs per step and rule (ADR-0021).
    ("events_event_enrichment", "details"),
    ("events_dedup_decision", "signals"),
    ("events_processing_step", "details"),
    # Stage outputs and per-method facts of the processing pipeline (ADR-0024).
    ("analysis_stage_run", "output"),
    ("analysis_record_content", "original_fields"),
    ("analysis_classification", "details"),
    ("analysis_extracted_entity", "attributes"),
    ("analysis_event_link", "evidence"),
    # The signals behind a correlation's label (ADR-0028).
    ("analysis_event_correlation", "evidence"),
    # Model items the text did not support, with their reasons (ADR-0025).
    ("analysis_extraction_run", "rejected"),
    # The analyst's parsed question, kept for audit (ADR-0026).
    ("analysis_analyst_answer", "interpreted"),
    # A translation's reference-free checks (ADR-0039).
    ("analysis_translation", "checks"),
    # A saved scenario's model snapshot, inputs and results, shaped by its model (ADR-0032).
    ("scenarios_scenario", "model_spec"),
    ("scenarios_scenario", "inputs"),
    ("scenarios_scenario", "results"),
    ("news_article", "matches"),  # which theme and word put it on each topic (ADR-0044)
}

TABLES = sorted(metadata.tables.values(), key=lambda t: t.name)


def _module(table_name: str) -> str:
    return table_name.split("_", 1)[0]


def test_every_table_is_module_prefixed() -> None:
    assert len(TABLES) == 38
    assert {_module(t.name) for t in TABLES} == set(MODULES)


@pytest.mark.parametrize("table", TABLES, ids=lambda t: t.name)
def test_uuid_primary_key(table: Table) -> None:
    [column] = table.primary_key.columns
    assert column.name == "id"
    assert isinstance(column.type, UUID)
    assert isinstance(column.server_default, DefaultClause)
    assert "uuidv7()" in str(column.server_default.arg)


@pytest.mark.parametrize("table", TABLES, ids=lambda t: t.name)
def test_timestamps_are_timezone_aware(table: Table) -> None:
    for column in table.columns:
        if isinstance(column.type, DateTime):
            assert column.type.timezone, f"{table.name}.{column.name}"
    assert "created_at" in table.columns


@pytest.mark.parametrize("table", TABLES, ids=lambda t: t.name)
def test_foreign_keys_declare_delete_rule_and_respect_boundaries(table: Table) -> None:
    for constraint in table.constraints:
        if not isinstance(constraint, ForeignKeyConstraint):
            continue
        assert constraint.ondelete in {"CASCADE", "RESTRICT", "SET NULL"}, constraint.name
        target = _module(constraint.referred_table.name)
        if target != _module(table.name):
            assert target in SPINE, f"{table.name} -> {constraint.referred_table.name}"


def _leading_columns(table: Table) -> set[str]:
    leading = {
        first.name for index in table.indexes if isinstance(first := index.expressions[0], Column)
    }
    for constraint in table.constraints:
        if isinstance(constraint, UniqueConstraint | PrimaryKeyConstraint) and constraint.columns:
            leading.add(next(iter(constraint.columns)).name)
    return leading


@pytest.mark.parametrize("table", TABLES, ids=lambda t: t.name)
def test_every_foreign_key_column_is_indexed(table: Table) -> None:
    """Deletes on the parent must not scan the child table."""
    leading = _leading_columns(table)
    for constraint in table.foreign_key_constraints:
        column = constraint.columns[0].name
        assert column in leading, f"{table.name}.{column} has no leading index"


def test_jsonb_only_where_allowed() -> None:
    used = {(t.name, c.name) for t in TABLES for c in t.columns if isinstance(c.type, JSONB)}
    assert used == ALLOWED_JSONB


def test_spatial_columns_are_wgs84_points_with_gist() -> None:
    spatial = [(t, c, c.type) for t in TABLES for c in t.columns if isinstance(c.type, Geography)]
    assert spatial
    for table, column, geography in spatial:
        assert geography.srid == 4326
        assert geography.geometry_type == "POINT"
        gist = [i for i in table.indexes if i.dialect_options["postgresql"]["using"] == "gist"]
        assert any(column.name in {getattr(e, "name", None) for e in i.expressions} for i in gist)


def test_geography_point_is_lon_lat_ewkt() -> None:
    assert geography_point(lat=10.5, lon=-20.25).data == "SRID=4326;POINT(-20.25 10.5)"


@pytest.mark.parametrize(
    ("lat", "lon"),
    [(90.01, 0.0), (-90.01, 0.0), (0.0, 180.01), (0.0, -180.01), (float("inf"), 0.0)],
)
def test_coordinates_outside_wgs84_are_rejected(lat: float, lon: float) -> None:
    with pytest.raises(ValueError, match="must be between"):
        validate_lat_lon(lat=lat, lon=lon)
