"""The database has PostGIS after migrations (run `make migrate` first)."""

import pytest
from sqlalchemy import create_engine, text

from worldnexus.core.settings import Settings

pytestmark = pytest.mark.integration


def test_postgis_extension_is_installed(settings: Settings) -> None:
    engine = create_engine(str(settings.database_url))
    try:
        with engine.connect() as connection:
            version = connection.execute(
                text("SELECT extversion FROM pg_extension WHERE extname = 'postgis'")
            ).scalar_one_or_none()
            point = connection.execute(
                text("SELECT ST_AsText(ST_SetSRID(ST_MakePoint(:lon, :lat), 4326))"),
                {"lon": 10.0, "lat": 20.0},
            ).scalar_one()
    finally:
        engine.dispose()
    assert version is not None
    assert point == "POINT(10 20)"
