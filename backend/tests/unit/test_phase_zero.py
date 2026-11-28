import asyncio
from datetime import UTC, datetime

import httpx
import pytest
from pydantic import ValidationError

from stormwatch.domain.models import Forecast, Point, Polygon, Position, SourceMetadata
from stormwatch.main import create_app
from stormwatch.providers.base import ForecastProvider, TimeWindow


@pytest.mark.parametrize("path", ["/health", "/api/v1/health"])
def test_health_without_providers(path: str) -> None:
    async def request() -> httpx.Response:
        transport = httpx.ASGITransport(app=create_app())
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.get(path)

    response = asyncio.run(request())
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.parametrize("position", [(181, 45), (23, 91), (-181, -91)])
def test_invalid_coordinates(position: tuple[float, float]) -> None:
    with pytest.raises(ValidationError):
        Point.model_validate({"type": "Point", "coordinates": position})


def test_timestamps_require_offsets_and_normalize_to_utc() -> None:
    payload = {"provider": "fixture", "product": "sample", "attribution": "test"}
    with pytest.raises(ValidationError):
        SourceMetadata.model_validate({**payload, "retrievedAt": "2026-11-28T11:00:00"})
    metadata = SourceMetadata.model_validate(
        {**payload, "retrievedAt": "2026-11-28T11:00:00+02:00"}
    )
    assert metadata.retrieved_at == datetime(2026, 11, 28, 9, tzinfo=UTC)
    assert "2026-11-28T09:00:00Z" in metadata.model_dump_json(by_alias=True)


def test_forecast_provider_mock() -> None:
    class MockForecast:
        async def forecast(self, point: Position, window: TimeWindow) -> list[Forecast]:
            assert point == (23.3, 42.7)
            assert window.start <= window.end
            return []

    provider: ForecastProvider = MockForecast()
    now = datetime(2026, 11, 28, tzinfo=UTC)
    assert asyncio.run(provider.forecast((23.3, 42.7), TimeWindow(now, now))) == []


def test_polygon_requires_closed_rings() -> None:
    with pytest.raises(ValidationError, match="rings must be closed"):
        Polygon.model_validate(
            {
                "type": "Polygon",
                "coordinates": [[[23, 42], [24, 42], [24, 43], [23, 43]]],
            }
        )
