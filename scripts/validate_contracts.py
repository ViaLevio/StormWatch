"""Regenerate or check the OpenAPI and JSON Schema artifacts."""

import argparse
import json
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker
from openapi_spec_validator import validate
from pydantic import BaseModel

from stormwatch.domain import installations, models
from stormwatch.providers.sentinel_detail import SatelliteAreaMetrics
from stormwatch.providers.sentinel_scenes import SentinelObservations
from stormwatch.providers.valhalla import TripRequest, TripResult

ROOT = Path(__file__).resolve().parents[1] / "contracts"
EXAMPLES = {
    "current.json": models.CurrentResponse,
    "forecast.json": models.ForecastResponse,
    "weather-summary.json": models.SummaryResponse,
    "hazards.json": models.HazardResponse,
    "hazards-empty.json": models.HazardResponse,
    "warnings.geojson": models.WarningResponse,
    "weather-layers.json": models.LayerResponse,
    "device-registration.json": installations.DeviceRegistration,
    "registered-device.json": installations.RegisteredDevice,
    "location-update.json": installations.LocationUpdate,
    "current-location.json": installations.CurrentLocation,
    "alert-preferences.json": installations.AlertPreferences,
    "provider-status.json": installations.ProviderStatusResponse,
}
SHARED = {
    "hazard": models.WeatherHazard,
    "warning": models.OfficialWarning,
    "weather-layer": models.WeatherLayer,
}


def schema(model: type[BaseModel]) -> dict:
    return model.model_json_schema(by_alias=True, mode="serialization")


def parameter(
    name: str, shape: dict, required: bool = False, location: str = "query"
) -> dict:
    return {"name": name, "in": location, "required": required, "schema": shape}


def openapi() -> dict:
    components: dict = {}
    parameters = [
        parameter("latitude", {"type": "number", "minimum": -90, "maximum": 90}, True),
        parameter(
            "longitude", {"type": "number", "minimum": -180, "maximum": 180}, True
        ),
    ]
    radius = parameter("radiusKm", {"type": "number", "minimum": 1, "maximum": 100})
    at = parameter("at", {"type": "string", "format": "date-time"})
    filters = parameter(
        "types",
        {"type": "array", "items": {"type": "string", "enum": list(models.HazardType)}},
    )
    window = [
        parameter(field, {"type": "string", "format": "date-time"})
        for field in ("startsAt", "endsAt")
    ]

    def content_for(model: type[BaseModel]) -> dict:
        definition = model.model_json_schema(
            by_alias=True,
            mode="serialization",
            ref_template="#/components/schemas/{model}",
        )
        for name, component in definition.pop("$defs", {}).items():
            if name in components and components[name] != component:
                raise ValueError(f"Conflicting OpenAPI definition for {name}")
            components[name] = component
        components[model.__name__] = definition
        content = {"schema": {"$ref": f"#/components/schemas/{model.__name__}"}}
        content["examples"] = {
            Path(filename).stem: {
                "value": json.loads((ROOT / "examples" / filename).read_text())
            }
            for filename, example_model in EXAMPLES.items()
            if example_model is model
        }
        if not content["examples"]:
            del content["examples"]
        return content

    def response(
        model: type[BaseModel], description: str, media: str = "application/json"
    ) -> dict:
        return {"description": description, "content": {media: content_for(model)}}

    errors = {
        status: response(models.ErrorResponse, description)
        for status, description in {
            "400": "Malformed request",
            "422": "Invalid input",
            "429": "Rate limit exceeded",
            "503": "Dependency unavailable",
        }.items()
    }
    routes = [
        ("/health", "health", models.Health, [], "application/json"),
        (
            "/weather/satellite-metrics",
            "satelliteMetrics",
            SatelliteAreaMetrics,
            [
                *parameters,
                parameter(
                    "capturedAt", {"type": "string", "format": "date-time"}, True
                ),
            ],
            "application/json",
        ),
        (
            "/weather/satellite-scenes",
            "satellite_scenes",
            SentinelObservations,
            parameters,
            "application/json",
        ),
        (
            "/weather/current",
            "current",
            models.CurrentResponse,
            parameters,
            "application/json",
        ),
        (
            "/weather/forecast",
            "forecast",
            models.ForecastResponse,
            [*parameters, *window],
            "application/json",
        ),
        (
            "/weather/summary",
            "summary",
            models.SummaryResponse,
            [*parameters, radius],
            "application/json",
        ),
        (
            "/weather/hazards",
            "listHazards",
            models.HazardResponse,
            [
                *parameters,
                radius,
                at,
                filters,
                parameter(
                    "limit",
                    {"type": "integer", "minimum": 1, "maximum": 100, "default": 50},
                ),
                parameter(
                    "offset",
                    {"type": "integer", "minimum": 0, "maximum": 10000, "default": 0},
                ),
            ],
            "application/json",
        ),
        (
            "/weather/hazards/{id}",
            "getHazard",
            models.WeatherHazard,
            [parameter("id", {"type": "string"}, True, "path")],
            "application/json",
        ),
        (
            "/weather/warnings",
            "warnings",
            models.WarningResponse,
            [*parameters, radius, at],
            "application/geo+json",
        ),
        (
            "/weather/layers",
            "layers",
            models.LayerResponse,
            [*parameters, at],
            "application/json",
        ),
    ]
    paths = {}
    for path, operation, model, params, media in routes:
        responses = {"200": response(model, "Success", media)}
        if model is not models.Health:
            responses.update(errors)
        if operation == "getHazard":
            responses["404"] = response(models.ErrorResponse, "Hazard not found")
        paths[f"/api/v1{path}"] = {
            "get": {
                "operationId": operation,
                "parameters": params,
                "responses": responses,
            }
        }
    security_schemes = {
        "InstallationBearer": {"type": "http", "scheme": "bearer"},
        "AdminBearer": {"type": "http", "scheme": "bearer"},
    }
    authenticated = response(models.ErrorResponse, "Authentication required")
    authenticated["headers"] = {"WWW-Authenticate": {"schema": {"type": "string"}}}
    access_errors = {"401": authenticated, "422": errors["422"], "503": errors["503"]}

    def request_body(model: type[BaseModel]) -> dict:
        return {"required": True, "content": {"application/json": content_for(model)}}

    def protected(
        operation: str, model: type[BaseModel], security: str = "InstallationBearer"
    ) -> dict:
        return {
            "operationId": operation,
            "security": [{security: []}],
            "responses": {"200": response(model, "Success"), **access_errors},
        }

    registration = protected("registerDevice", installations.RegisteredDevice)
    registration["security"].insert(0, {})
    registration["requestBody"] = request_body(installations.DeviceRegistration)
    registration["responses"]["200"]["description"] = "Existing installation updated"
    registration["responses"]["201"] = response(
        installations.RegisteredDevice, "Installation created"
    )
    registration["responses"]["409"] = response(
        models.ErrorResponse, "Installation platform mismatch"
    )
    paths["/api/v1/weather/satellite-detail"] = {
        "get": {
            "operationId": "satelliteDetail",
            "parameters": [
                *parameters,
                parameter(
                    "capturedAt", {"type": "string", "format": "date-time"}, True
                ),
            ],
            "responses": {
                "200": {
                    "description": "True-color Sentinel-2 PNG around the selected point",
                    "content": {
                        "image/png": {"schema": {"type": "string", "format": "binary"}}
                    },
                },
                "422": errors["422"],
                "503": errors["503"],
            },
        }
    }
    paths["/api/v1/weather/geocolour/{frame}/{z}/{x}/{y}.png"] = {
        "get": {
            "operationId": "geocolourTile",
            "parameters": [
                parameter("frame", {"type": "string"}, True, "path"),
                *[
                    parameter(axis, {"type": "integer", "minimum": 0}, True, "path")
                    for axis in ("z", "x", "y")
                ],
            ],
            "responses": {
                "200": {
                    "description": "Timestamped EUMETSAT GeoColour PNG tile",
                    "content": {
                        "image/png": {"schema": {"type": "string", "format": "binary"}}
                    },
                },
                "422": errors["422"],
                "503": errors["503"],
            },
        }
    }
    paths["/api/v1/weather/flood-tiles/{layer}/{day}/{z}/{x}/{y}.png"] = {
        "get": {
            "operationId": "observedFloodTile",
            "parameters": [
                parameter(
                    "layer",
                    {"type": "string", "enum": ["extent", "footprint"]},
                    True,
                    "path",
                ),
                parameter("day", {"type": "string", "format": "date"}, True, "path"),
                *[
                    parameter(axis, {"type": "integer", "minimum": 0}, True, "path")
                    for axis in ("z", "x", "y")
                ],
            ],
            "responses": {
                "200": {
                    "description": "Dated Copernicus Global Flood Monitoring PNG tile",
                    "content": {
                        "image/png": {"schema": {"type": "string", "format": "binary"}}
                    },
                },
                "422": errors["422"],
                "503": errors["503"],
            },
        }
    }
    paths["/api/v1/routes/plan"] = {
        "post": {
            "operationId": "planTrip",
            "requestBody": request_body(TripRequest),
            "responses": {
                "200": response(TripResult, "Candidate routes and warning comparison"),
                "422": errors["422"],
                "503": errors["503"],
            },
        }
    }
    paths["/api/v1/devices"] = {"post": registration}

    get_location = protected("getCurrentLocation", installations.CurrentLocation)
    get_location["responses"]["404"] = response(
        models.ErrorResponse, "No monitored location"
    )
    put_location = protected("updateCurrentLocation", installations.CurrentLocation)
    put_location["requestBody"] = request_body(installations.LocationUpdate)
    paths["/api/v1/locations/current"] = {
        "get": get_location,
        "put": put_location,
        "delete": {
            "operationId": "deleteCurrentLocation",
            "security": [{"InstallationBearer": []}],
            "responses": {"204": {"description": "Location removed"}, **access_errors},
        },
    }

    put_preferences = protected("updatePreferences", installations.AlertPreferences)
    put_preferences["requestBody"] = request_body(installations.AlertPreferences)
    paths["/api/v1/preferences"] = {
        "get": protected("getPreferences", installations.AlertPreferences),
        "put": put_preferences,
    }
    paths["/api/v1/admin/providers/status"] = {
        "get": protected(
            "getProviderStatus", installations.ProviderStatusResponse, "AdminBearer"
        )
    }

    return {
        "openapi": "3.1.0",
        "info": {
            "title": "StormWatch",
            "version": "0.1.0",
            "description": "StormWatch v1 API. The initial runtime serves synthetic fixtures.",
        },
        "paths": paths,
        "components": {"schemas": components, "securitySchemes": security_schemes},
    }


def check_examples() -> None:
    for filename, model in EXAMPLES.items():
        raw = (ROOT / "examples" / filename).read_text()
        Draft202012Validator(schema(model), format_checker=FormatChecker()).validate(
            json.loads(raw)
        )
        instance = model.model_validate_json(raw)
        assert (
            model.model_validate_json(instance.model_dump_json(by_alias=True))
            == instance
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--write", action="store_true", help="Update the committed files"
    )
    args = parser.parse_args()
    check_examples()
    contract = openapi()
    validate(contract)
    files = {ROOT / "openapi.yaml": contract}
    for name, model in SHARED.items():
        definition = {
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            **schema(model),
        }
        Draft202012Validator.check_schema(definition)
        files[ROOT / "schemas" / f"{name}.schema.json"] = definition
    for path, data in files.items():
        rendered = json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
        if args.write:
            path.write_text(rendered)
        elif not path.exists() or path.read_text() != rendered:
            raise SystemExit(
                f"{path.relative_to(ROOT.parent)} has drifted. Run with --write."
            )
    print(f"Validated OpenAPI, {len(SHARED)} JSON Schemas and {len(EXAMPLES)} fixtures")


if __name__ == "__main__":
    main()
