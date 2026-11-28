from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Protocol

from pydantic import BaseModel

from stormwatch.domain import models


def load_fixture[Model: BaseModel](directory: Path, filename: str, model: type[Model]) -> Model:
    return model.model_validate_json((directory / filename).read_bytes())


@dataclass(frozen=True)
class WeatherQuery:
    latitude: float
    longitude: float
    radius_km: float | None = None
    at: datetime | None = None


class WeatherService(Protocol):
    def current(self, query: WeatherQuery) -> models.CurrentResponse: ...

    def forecast(
        self, query: WeatherQuery, start: datetime | None, end: datetime | None
    ) -> models.ForecastResponse: ...

    def summary(self, query: WeatherQuery) -> models.SummaryResponse: ...

    def hazards(
        self, query: WeatherQuery, types: list[models.HazardType]
    ) -> models.HazardResponse: ...

    def hazard(self, hazard_id: str) -> models.WeatherHazard | None: ...

    def warnings(self, query: WeatherQuery) -> models.WarningResponse: ...


class LayerCatalog(Protocol):
    def layers(self, query: WeatherQuery) -> models.LayerResponse: ...


def fixture_covers(query: WeatherQuery) -> bool:
    return 42.5 <= query.latitude <= 42.9 and 23.1 <= query.longitude <= 23.6


def overlaps(start: datetime, end: datetime | None, at: datetime | None) -> bool:
    return at is None or (start <= at and (end is None or at <= end))


class FixtureWeatherService:
    def __init__(self, directory: Path) -> None:
        self._current = load_fixture(directory, "current.json", models.CurrentResponse)
        self._forecast = load_fixture(directory, "forecast.json", models.ForecastResponse)
        self._hazards = load_fixture(directory, "hazards.json", models.HazardResponse)
        self._warnings = load_fixture(directory, "warnings.geojson", models.WarningResponse)
        self._summary = load_fixture(directory, "weather-summary.json", models.SummaryResponse)

    def current(self, query: WeatherQuery) -> models.CurrentResponse:
        if fixture_covers(query):
            return self._current
        return models.CurrentResponse(stale=False, partial=False, observation=None)

    def forecast(
        self, query: WeatherQuery, start: datetime | None, end: datetime | None
    ) -> models.ForecastResponse:
        if not fixture_covers(query):
            return models.ForecastResponse(stale=False, partial=False, forecasts=[])
        forecasts = [
            item
            for item in self._forecast.forecasts
            if (start is None or start <= item.valid_at) and (end is None or item.valid_at <= end)
        ]
        return self._forecast.model_copy(update={"forecasts": forecasts})

    def hazards(self, query: WeatherQuery, types: list[models.HazardType]) -> models.HazardResponse:
        if not fixture_covers(query):
            return models.HazardResponse(stale=False, partial=False, hazards=[])
        hazards = [
            item
            for item in self._hazards.hazards
            if (not types or item.type in types)
            and overlaps(item.starts_at, item.ends_at, query.at)
        ]
        return self._hazards.model_copy(update={"hazards": hazards})

    def hazard(self, hazard_id: str) -> models.WeatherHazard | None:
        for item in self._hazards.hazards:
            if item.id == hazard_id:
                return item
        return None

    def warnings(self, query: WeatherQuery) -> models.WarningResponse:
        if not fixture_covers(query):
            return models.WarningResponse(
                stale=False, partial=False, type="FeatureCollection", features=[]
            )
        features = [
            feature
            for feature in self._warnings.features
            if overlaps(feature.properties.starts_at, feature.properties.ends_at, query.at)
        ]
        return self._warnings.model_copy(update={"features": features})

    def summary(self, query: WeatherQuery) -> models.SummaryResponse:
        current = self.current(query)
        forecast = self.forecast(query, None, None)
        hazards = self.hazards(query, [])
        return models.SummaryResponse(
            stale=current.stale or forecast.stale or hazards.stale,
            partial=fixture_covers(query) and self._summary.partial,
            unavailable_sources=self._summary.unavailable_sources if fixture_covers(query) else [],
            current=current,
            forecast=forecast,
            hazards=hazards,
        )


class FixtureLayerCatalog:
    def __init__(self, directory: Path) -> None:
        self._layers = load_fixture(directory, "weather-layers.json", models.LayerResponse)

    def layers(self, query: WeatherQuery) -> models.LayerResponse:
        if not fixture_covers(query):
            return models.LayerResponse(stale=False, partial=False, layers=[])
        if query.at is None:
            return self._layers
        layers = []
        for layer in self._layers.layers:
            frames = [
                frame
                for frame in layer.frames
                if overlaps(
                    frame.observed_at or frame.valid_at or query.at, frame.expires_at, query.at
                )
            ]
            if frames:
                layers.append(layer.model_copy(update={"frames": frames}))
        return self._layers.model_copy(update={"layers": layers})
