"""RainViewer observed radar frame catalog behind the shared RadarProvider protocol."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import httpx

from stormwatch.domain.models import Bounds, WeatherLayerFrame
from stormwatch.geo.tiles import mercator_extent
from stormwatch.normalization.times import utc_window
from stormwatch.providers.base import (
    ProviderCoverageUnavailable,
    ProviderLicenseRestricted,
    TimeWindow,
)
from stormwatch.providers.http import check_timeout
from stormwatch.providers.radar.client import weather_maps
from stormwatch.providers.radar.normalizer import normalize_radar_frames


class RainViewerRadarProvider:
    """Observed radar frames only. RainViewer's free API is for personal and educational use,
    so composition must confirm deployment terms explicitly."""

    def __init__(
        self,
        client: httpx.AsyncClient,
        *,
        deployment_terms_confirmed: bool = False,
        timeout_seconds: float = 8,
        stale_after: timedelta = timedelta(minutes=30),
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._client = client
        self._terms_confirmed = deployment_terms_confirmed
        self._timeout = check_timeout(timeout_seconds)
        self._stale_after = stale_after
        self._clock = clock

    async def radar_frames(self, region: Bounds, window: TimeWindow) -> list[WeatherLayerFrame]:
        window = utc_window(window)
        extent = mercator_extent(region)
        if not self._terms_confirmed:
            raise ProviderLicenseRestricted("RainViewer deployment terms are not confirmed")
        if extent is None:
            raise ProviderCoverageUnavailable("The region is outside the Web Mercator map extent")
        now = self._clock()
        raw = await weather_maps(self._client, timeout_seconds=self._timeout, now=now)
        return normalize_radar_frames(raw, extent, window, now, self._stale_after)
