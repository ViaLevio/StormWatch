"""Run the normal v1 fixture API with local XYZ images and controllable summary errors."""

import math
import struct
import zlib
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from pathlib import Path

from fastapi import Request, Response
from stormwatch.config.settings import Settings
from stormwatch.domain.models import LayerResponse
from stormwatch.main import create_app
from stormwatch.services.weather import FixtureLayerCatalog, WeatherQuery

ROOT = Path(__file__).resolve().parents[3]
FIXTURES = ROOT / "contracts" / "examples"
FRAMES = {"satellite-0", "satellite-1", "radar-0", "radar-1"}


class SyntheticTileCatalog(FixtureLayerCatalog):
    def layers(self, query: WeatherQuery) -> LayerResponse:
        catalog = super().layers(query)
        layers = []
        for layer in catalog.layers:
            frames = [
                frame.model_copy(
                    update={
                        "tile_url_template": (
                            f"/verification/tiles/{frame.id}/{{z}}/{{x}}/{{y}}.png"
                        ),
                        "expires_at": datetime.now(UTC) - timedelta(seconds=10)
                        if frame.id == "radar-0"
                        else frame.expires_at,
                    }
                )
                if frame.id in FRAMES
                else frame
                for frame in layer.frames
            ]
            layers.append(layer.model_copy(update={"frames": frames}))
        return catalog.model_copy(update={"layers": layers})


app = create_app(
    Settings(
        fixture_dir=FIXTURES,
        database_url=None,
        redis_url=None,
        export_telemetry=False,
        live_forecasts=False,
        live_hazard_map=False,
    ),
    layers=SyntheticTileCatalog(FIXTURES),
)
app.state.summary_status = 200
app.state.tile_counts = {}


@app.middleware("http")
async def summary_failure(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    status = request.app.state.summary_status
    if request.url.path == "/api/v1/weather/summary" and status != 200:
        return Response(status_code=status)
    return await call_next(request)


@app.post("/verification/summary/{status}")
def set_summary_status(status: int) -> Response:
    if status not in (200, 429, 503):
        return Response(status_code=400)
    app.state.summary_status = status
    return Response(status_code=204)


@app.get("/verification/status")
def verification_status() -> dict[str, dict[str, int]]:
    return {"tileCounts": app.state.tile_counts}


@app.get("/verification/tiles/{frame}/{z}/{x}/{y}.png")
async def tile(frame: str, z: int, x: int, y: int) -> Response:
    if frame not in FRAMES or not 0 <= z <= 16 or not 0 <= x < 2**z or not 0 <= y < 2**z:
        return Response(status_code=404)
    app.state.tile_counts[frame] = app.state.tile_counts.get(frame, 0) + 1
    return Response(
        synthetic_tile(frame, z, x, y),
        media_type="image/png",
        headers={"Cache-Control": "no-store"},
    )


@lru_cache(maxsize=96)
def synthetic_tile(frame: str, z: int, x: int, y: int) -> bytes:
    """Plot the same synthetic pattern near Sofia at every zoom level."""
    size = 256
    world = size * 2**z
    center_lon = 23.2 + 0.45 * int(frame[-1])
    color = bytes((60, 216, 120) if frame.startswith("radar") else (178, 202, 244))
    distances = [
        ((360 * (size * x + column) / world - 180 - center_lon) / 0.95) ** 2
        for column in range(size)
    ]
    pixels = bytearray()
    for row in range(size):
        latitude = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * (size * y + row) / world))))
        north_distance = ((latitude - 42.7) / 0.52) ** 2
        pixels.append(0)
        for east_distance in distances:
            opacity = int(200 * max(0.0, 1 - east_distance - north_distance))
            pixels.extend(color + bytes((opacity,)))

    def chunk(kind: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(kind + data)
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", crc)

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(pixels))
        + chunk(b"IEND", b"")
    )
