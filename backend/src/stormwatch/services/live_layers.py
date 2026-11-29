"""Live observed radar catalog for the web map."""

from datetime import UTC, datetime, timedelta

from stormwatch.domain.models import LayerResponse, WeatherLayer
from stormwatch.providers.base import ProviderError, RadarProvider, TimeWindow
from stormwatch.services.weather import WeatherQuery

RADAR_EXTENT = (-180.0, -85.0, 180.0, 85.0)


class LiveRadarLayers:
    def __init__(self, provider: RadarProvider) -> None:
        self.provider = provider

    async def layers(self, query: WeatherQuery) -> LayerResponse:
        end = query.at or datetime.now(UTC)
        try:
            frames = await self.provider.radar_frames(
                RADAR_EXTENT, TimeWindow(end - timedelta(hours=2), end)
            )
        except ProviderError:
            frames = []
        layers = (
            [
                WeatherLayer(
                    id="rainviewer-radar",
                    type="RADAR",
                    title="Observed precipitation radar",
                    frames=frames,
                    attribution="Radar data by RainViewer.com",
                )
            ]
            if frames
            else []
        )
        return LayerResponse(
            layers=layers,
            stale=bool(frames) and frames[-1].stale,
            partial=True,
            unavailable_sources=["weather satellite"]
            if frames
            else ["RainViewer", "weather satellite"],
        )
