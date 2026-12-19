"""The SDK's models match the API's published OpenAPI document (sdks/openapi.json).

Every field a model declares must exist in its API schema, and every field the
model requires must be required there too, so the SDK never expects data the API
does not promise. The backend checks that sdks/openapi.json is current.
"""

import json
import typing
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel

from worldnexus_sdk import models

SNAPSHOT = Path(__file__).resolve().parents[2] / "openapi.json"
MODEL_TO_SCHEMA: dict[type[BaseModel], str] = {
    models.CategoryRef: "CategoryRef",
    models.Severity: "SeverityOut",
    models.CountryRef: "CountryRefOut",
    models.Point: "PointOut",
    models.Source: "SourceOut",
    models.Event: "EventSummary",
    models.EventDetail: "EventDetail",
    models.EarthquakeDetails: "EarthquakeDetails",
    models.Earthquake: "Earthquake",
    models.WeatherDetails: "WeatherDetails",
    models.WeatherEvent: "WeatherEvent",
    models.Country: "CountryOut",
    models.ProviderHealth: "HealthOut",
    models.ProviderAttribution: "AttributionOut",
    models.Provider: "ProviderStatus",
    models.Liveness: "Liveness",
    models.Readiness: "Readiness",
}


@pytest.fixture(scope="module")
def schemas() -> dict[str, Any]:
    if not SNAPSHOT.is_file():
        pytest.skip("sdks/openapi.json is not available here")
    document: dict[str, Any] = json.loads(SNAPSHOT.read_text())
    return document["components"]["schemas"]  # type: ignore[no-any-return]


@pytest.mark.parametrize("model", list(MODEL_TO_SCHEMA), ids=lambda m: m.__name__)
def test_model_fields_exist_in_the_api_schema(
    model: type[BaseModel], schemas: dict[str, Any]
) -> None:
    schema = schemas[MODEL_TO_SCHEMA[model]]
    properties = set(schema.get("properties", {}))
    required_by_api = set(schema.get("required", []))
    declared = set(model.model_fields)
    required_by_sdk = {name for name, field in model.model_fields.items() if field.is_required()}
    assert declared <= properties, f"not in the API: {declared - properties}"
    assert required_by_sdk <= required_by_api, (
        f"optional in the API: {required_by_sdk - required_by_api}"
    )


def test_severity_levels_match(schemas: dict[str, Any]) -> None:
    assert set(schemas["SeverityLevel"]["enum"]) == set(typing.get_args(models.SeverityLevel))
