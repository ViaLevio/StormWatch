"""Live observed radar and satellite catalogs for the web map."""

import asyncio
from datetime import UTC, datetime, timedelta

from stormwatch.domain.models import LayerResponse, WeatherLayer
from stormwatch.providers.base import ProviderError, RadarProvider, SatelliteProvider, TimeWindow
from stormwatch.services.weather import WeatherQuery

RADAR_EXTENT = (-180.0, -85.0, 180.0, 85.0)
GEOCOLOUR = "mtg_fd:rgb_geocolour"


class LiveImageryLayers:
    def __init__(
        self, radar: RadarProvider | None = None, satellite: SatelliteProvider | None = None
    ) -> None:
        self.radar = radar
        self.satellite = satellite

    async def layers(self, query: WeatherQuery) -> LayerResponse:
        end = query.at or datetime.now(UTC)
        radar, satellite = await asyncio.gather(self._radar(end), self._satellite(query, end))
        missing = []
        if radar is None:
            missing.append("RainViewer")
        if satellite is None:
            missing.append("weather satellite")
        layers = [layer for layer in (radar, satellite) if layer is not None]
        return LayerResponse(
            layers=layers,
            stale=bool(layers) and all(layer.frames[-1].stale for layer in layers),
            partial=bool(missing),
            unavailable_sources=missing,
        )

    async def _radar(self, end: datetime) -> WeatherLayer | None:
        if self.radar is None:
            return None
        try:
            frames = await self.radar.radar_frames(
                RADAR_EXTENT, TimeWindow(end - timedelta(hours=2), end)
            )
        except ProviderError:
            return None
        if not frames:
            return None
        return WeatherLayer(
            id="rainviewer-radar",
            type="RADAR",
            title="Observed precipitation radar",
            frames=frames,
            attribution="Radar data by RainViewer.com",
        )

    async def _satellite(self, query: WeatherQuery, end: datetime) -> WeatherLayer | None:
        if self.satellite is None:
            return None
        lon, lat = query.longitude, query.latitude
        extent = (max(-180, lon - 3), max(-90, lat - 2), min(180, lon + 3), min(90, lat + 2))
        try:
            frames = await self.satellite.frames(
                GEOCOLOUR, extent, TimeWindow(end - timedelta(minutes=90), end)
            )
        except ProviderError:
            return None
        if not frames:
            return None
        return WeatherLayer(
            id="meteosat-geocolour",
            type="SATELLITE",
            title="Meteosat cloud imagery",
            frames=frames[-7:],
            attribution="EUMETSAT / NASA",
        )
