"""GET /api/v1/countries serves the ISO 3166-1 list loaded by migration 0005."""

import httpx2
import pytest

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def test_lists_iso_countries_sorted_by_name(db_api_client: httpx2.AsyncClient) -> None:
    response = await db_api_client.get("/api/v1/countries")

    assert response.status_code == 200
    assert response.headers["cache-control"].startswith("public")
    countries = response.json()["data"]
    assert len(countries) >= 249
    # Database collation order: compare a few unambiguous neighbours only.
    names = [c["name"] for c in countries]
    assert names.index("Afghanistan") < names.index("Brazil") < names.index("Zimbabwe")
    india = next(c for c in countries if c["code"] == "IN")
    assert india == {"code": "IN", "alpha3": "IND", "name": "India"}
