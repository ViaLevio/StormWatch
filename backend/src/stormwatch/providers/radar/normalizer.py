"""Map RainViewer observed radar frames to shared map layer frames."""

import re
from datetime import UTC, datetime, timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from stormwatch.domain.models import Bounds, SourceMetadata, WeatherLayerFrame
from stormwatch.providers.base import (
    ProviderCoverageUnavailable,
    ProviderResponseInvalid,
    TimeWindow,
)

TILE_HOST = "https://tilecache.rainviewer.com"
MAX_ZOOM = 7
MAX_FRAMES = 64
CLOCK_SKEW = timedelta(minutes=5)
PATH = re.compile(r"/v2/radar/[A-Za-z0-9_-]{1,64}")


class ProviderModel(BaseModel):
    model_config = ConfigDict(strict=True, allow_inf_nan=False)


class RadarFrameEntry(ProviderModel):
    time: int = Field(gt=0)
    path: str

    @field_validator("path")
    @classmethod
    def check_path(cls, value: str) -> str:
        if not PATH.fullmatch(value):
            raise ValueError("Unexpected radar tile path")
        return value


class RadarSection(ProviderModel):
    past: list[RadarFrameEntry] = Field(max_length=MAX_FRAMES)


class WeatherMaps(ProviderModel):
    host: Literal["https://tilecache.rainviewer.com"]
    radar: RadarSection


def source(retrieved_at: datetime, observed_at: datetime) -> SourceMetadata:
    return SourceMetadata(
        provider="RainViewer",
        product="Weather Maps radar composite, past frames",
        retrieved_at=retrieved_at,
        observed_at=observed_at,
        attribution="Radar data by RainViewer.com",
        source_url="https://www.rainviewer.com/api.html",
    )


def tile_url_template(path: str) -> str:
    # 256 px tiles, colour scheme 2, smoothing on, snow colouring on.
    return f"{TILE_HOST}{path}/256/{{z}}/{{x}}/{{y}}/2/1_1.png"


def normalize_radar_frames(
    raw: bytes,
    extent: Bounds,
    window: TimeWindow,
    retrieved_at: datetime,
    stale_after: timedelta,
) -> list[WeatherLayerFrame]:
    """Return observed frames inside the window, oldest first.

    The catalog's nowcast section is ignored: StormWatch only exposes observed precipitation.
    The bounds describe the requested map extent; a tile does not establish radar coverage.
    """
    try:
        catalog = WeatherMaps.model_validate_json(raw)
    except ValidationError:
        raise ProviderResponseInvalid("RainViewer returned an invalid radar catalog") from None
    if not catalog.radar.past:
        raise ProviderCoverageUnavailable("RainViewer supplied no observed radar frames")

    entries: dict[datetime, RadarFrameEntry] = {}
    for entry in catalog.radar.past:
        observed_at = datetime.fromtimestamp(entry.time, UTC)
        if observed_at > retrieved_at + CLOCK_SKEW:
            raise ProviderResponseInvalid("RainViewer listed a past frame in the future")
        entries[observed_at] = entry

    return [
        WeatherLayerFrame(
            id=f"rainviewer-{entry.time}",
            format="RASTER",
            crs="EPSG:3857",
            bbox=extent,
            tile_url_template=tile_url_template(entry.path),
            observed_at=observed_at,
            stale=retrieved_at - observed_at > stale_after,
            source=source(retrieved_at, observed_at),
        )
        for observed_at, entry in sorted(entries.items())
        if window.start <= observed_at <= window.end
    ]
