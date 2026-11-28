import asyncio
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from jsonschema import Draft202012Validator, FormatChecker

from stormwatch.config.settings import Settings
from stormwatch.domain import models
from stormwatch.main import create_app

ROOT = Path(__file__).resolve().parents[3]
SOFIA = {"latitude": 42.6977, "longitude": 23.3219}


@asynccontextmanager
async def client(settings: Settings | None = None) -> AsyncIterator[httpx.AsyncClient]:
    app = create_app(settings)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
            yield http


def test_weather_examples_validate_against_committed_contract() -> None:
    spec = json.loads((ROOT / "contracts/openapi.yaml").read_text())
    examples = {
        "current": ("current.json", models.CurrentResponse),
        "forecast": ("forecast.json", models.ForecastResponse),
        "summary": ("weather-summary.json", models.SummaryResponse),
        "hazards": ("hazards.json", models.HazardResponse),
        "warnings": ("warnings.geojson", models.WarningResponse),
        "layers": ("weather-layers.json", models.LayerResponse),
    }

    async def check() -> None:
        async with client() as http:
            assert (await http.get("/ready")).json() == {"status": "ok"}
            for route, (filename, model) in examples.items():
                path = f"/api/v1/weather/{route}"
                response = await http.get(path, params=SOFIA)
                assert response.status_code == 200
                assert response.headers["x-request-id"]
                content_type = response.headers["content-type"]
                schema = spec["paths"][path]["get"]["responses"]["200"]["content"][content_type][
                    "schema"
                ]
                validator = Draft202012Validator(
                    {**schema, "components": spec["components"]},
                    format_checker=FormatChecker(),
                )
                payload = response.json()
                validator.validate(payload)
                fixture = json.loads((ROOT / "contracts/examples" / filename).read_text())
                assert model.model_validate(payload) == model.model_validate(fixture)
                if route == "warnings":
                    warning = payload["features"][0]["properties"]
                    assert warning["authoritySeverity"] == "Severe"
                    assert warning["severity"] == "HIGH"

    asyncio.run(check())


def test_filters_and_empty_coverage() -> None:
    async def check() -> None:
        async with client() as http:
            hazards = "/api/v1/weather/hazards"
            response = await http.get(hazards, params={**SOFIA, "types": "FOG"})
            assert [item["id"] for item in response.json()["hazards"]] == ["fog-1"]
            assert (await http.get(f"{hazards}/fog-1")).json()["visibilityM"] == 300
            assert (await http.get(hazards, params={"latitude": 0, "longitude": 0})).json()[
                "hazards"
            ] == []
            assert (await http.get(hazards, params={**SOFIA, "at": "2026-11-28T08:00:00Z"})).json()[
                "hazards"
            ] == []
            forecast = await http.get(
                "/api/v1/weather/forecast",
                params={**SOFIA, "endsAt": "2026-11-28T11:00:00Z"},
            )
            assert forecast.json()["forecasts"] == []

    asyncio.run(check())


def test_validation_and_not_found_use_error_contract() -> None:
    async def check() -> None:
        async with client() as http:
            hazards = "/api/v1/weather/hazards"
            for query in (
                {**SOFIA, "latitude": 91},
                {**SOFIA, "longitude": 181},
                {**SOFIA, "radiusKm": 0},
                {**SOFIA, "radiusKm": 101},
                {**SOFIA, "at": "2026-11-28T08:00:00"},
                {**SOFIA, "at": "1795852800"},
                {**SOFIA, "types": "INVALID"},
            ):
                response = await http.get(hazards, params=query)
                assert response.status_code == 422, response.text
                body = models.ErrorResponse.model_validate(response.json())
                assert body.request_id == response.headers["x-request-id"]
            response = await http.get(f"{hazards}/missing")
            assert response.status_code == 404
            assert response.json()["code"] == "HAZARD_NOT_FOUND"

    asyncio.run(check())


def test_readiness_detects_missing_fixtures(tmp_path: Path) -> None:
    async def check() -> None:
        async with client(Settings(fixture_dir=tmp_path)) as http:
            assert (await http.get("/health")).status_code == 200
            assert (await http.get("/ready")).status_code == 503
            response = await http.get("/api/v1/weather/current", params=SOFIA)
            assert response.status_code == 503
            assert response.json()["code"] == "WEATHER_UNAVAILABLE"

    asyncio.run(check())


def test_hazard_pagination_and_optional_database() -> None:
    async def check() -> None:
        async with client(Settings(database_url=None, admin_token=None)) as http:
            route = "/api/v1/weather/hazards"
            first = await http.get(route, params={**SOFIA, "limit": 1})
            assert len(first.json()["hazards"]) == 1
            assert first.json()["nextOffset"] == 1
            second = await http.get(route, params={**SOFIA, "limit": 1, "offset": 1})
            assert second.json()["hazards"][0]["id"] != first.json()["hazards"][0]["id"]
            assert second.json()["nextOffset"] is None
            assert (await http.get(route, params={**SOFIA, "limit": 101})).status_code == 422
            assert (await http.get(route, params={**SOFIA, "offset": -1})).status_code == 422
            response = await http.post("/api/v1/devices", json={"platform": "IOS"})
            assert response.status_code == 503
            assert response.json()["code"] == "DATABASE_UNAVAILABLE"
            assert (await http.get("/api/v1/admin/providers/status")).json()[
                "code"
            ] == "ADMIN_UNAVAILABLE"

    asyncio.run(check())
