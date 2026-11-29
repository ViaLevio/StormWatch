"""Retrieve OSM driving routes and compare sampled passage times with official warnings."""

import asyncio
import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from math import ceil
from typing import Annotated, Literal

import httpx
from pydantic import Field, ValidationError

from stormwatch.domain.models import (
    ContractModel,
    CrashHistory,
    CrashHotspot,
    Position,
    Timestamp,
)
from stormwatch.geo.distance import distance_km
from stormwatch.geo.intersections import Geometry, contains, polygons
from stormwatch.providers.base import ProviderUnavailable
from stormwatch.providers.meteoalarm import MeteoAlarmWarnings, district_geometries


class RoutePoint(ContractModel):
    latitude: Annotated[float, Field(ge=-90, le=90)]
    longitude: Annotated[float, Field(ge=-180, le=180)]


class TripRequest(ContractModel):
    origin: RoutePoint
    destination: RoutePoint
    departure_at: Timestamp | None = None


class Line(ContractModel):
    type: Literal["LineString"]
    coordinates: Annotated[list[Position], Field(min_length=2, max_length=20_000)]


class Candidate(ContractModel):
    distance: Annotated[float, Field(gt=0, le=5_000_000)]
    duration: Annotated[float, Field(gt=0, le=604_800)]
    geometry: Line


class RouteResult(Candidate):
    arrival_at: Timestamp
    weather: Literal["severe", "no-severe-found", "unknown"]
    warning: str | None = None
    encounter_at: Timestamp | None = None
    # None means crash history is unavailable. An empty list means none were found.
    crash_hotspots: list[CrashHotspot] | None = None


class TripResult(ContractModel):
    routes: list[RouteResult]
    suggested_index: int | None = None
    crash_history: CrashHistory | None = None


def samples(path: list[Position]) -> list[tuple[Position, float]]:
    lengths = [distance_km(a, b) for a, b in zip(path, path[1:], strict=False)]
    total = sum(lengths)
    if not 0 < total <= 900 or any(
        abs(a[0] - b[0]) > 180 for a, b in zip(path, path[1:], strict=False)
    ):
        return []
    points = [(path[0], 0.0)]
    distance = 0.0
    spacing = max(0.5, total / 650)
    next_sample = spacing
    for (a, b), length in zip(zip(path, path[1:], strict=False), lengths, strict=True):
        for _ in range(ceil(length / spacing)):
            if next_sample >= distance + length:
                break
            fraction = (next_sample - distance) / length
            point = (a[0] + (b[0] - a[0]) * fraction, a[1] + (b[1] - a[1]) * fraction)
            points.append((point, next_sample / total))
            next_sample += spacing
        distance += length
    points.append((path[-1], 1.0))
    return points


def bounded_geometry(geometry: Geometry) -> Callable[[Position], bool]:
    vertices = [point for rings in polygons(geometry) for point in rings[0]]
    west = min(point[0] for point in vertices)
    east = max(point[0] for point in vertices)
    south = min(point[1] for point in vertices)
    north = max(point[1] for point in vertices)
    return (
        lambda point: west <= point[0] <= east
        and south <= point[1] <= north
        and contains(geometry, point)
    )


class Valhalla:
    def __init__(self, client: httpx.AsyncClient, url: str, warnings: MeteoAlarmWarnings) -> None:
        self.client = client
        self.url = url.rstrip("/") + "/route"
        self.warnings = warnings

    async def candidates(self, trip: TripRequest) -> list[Candidate]:
        try:
            async with (
                asyncio.timeout(12),
                self.client.stream(
                    "POST",
                    self.url,
                    headers={"X-Client-Id": "ViaLevio-StormWatch"},
                    json={
                        "locations": [
                            {"lat": point.latitude, "lon": point.longitude}
                            for point in (trip.origin, trip.destination)
                        ],
                        "costing": "auto",
                        "format": "osrm",
                        "shape_format": "geojson",
                        "alternates": 2,
                        "directions_type": "none",
                    },
                    follow_redirects=False,
                ) as response,
            ):
                if response.status_code != 400:
                    response.raise_for_status()
                data = bytearray()
                async for chunk in response.aiter_bytes(chunk_size=65536):
                    data.extend(chunk)
                    if len(data) > 2_000_000:
                        raise ValueError("Route response too large")
            payload = json.loads(data)
            if isinstance(payload, dict) and payload.get("code") in {"NoRoute", "NoSegment"}:
                return []
            response.raise_for_status()
            return [
                Candidate.model_validate(
                    {key: route[key] for key in ("distance", "duration", "geometry")}
                )
                for route in payload["routes"][:3]
            ]
        except (httpx.HTTPError, TimeoutError, ValidationError, ValueError, KeyError, TypeError):
            raise ProviderUnavailable("Routing service unavailable") from None

    async def plan(self, trip: TripRequest) -> TripResult:
        departure = trip.departure_at or datetime.now(UTC)
        candidates = sorted(await self.candidates(trip), key=lambda item: item.duration)
        if not candidates:
            return TripResult(routes=[])
        catalogue = await self.warnings.route_warnings()
        districts = [bounded_geometry(geometry) for geometry in district_geometries().values()]
        warnings = [
            (item.properties, bounded_geometry(item.geometry))
            for item in catalogue.features
            if item.properties.severity in {"HIGH", "CRITICAL"} and polygons(item.geometry)
        ]
        routes = []
        for candidate in candidates:
            arrival = departure + timedelta(seconds=candidate.duration)
            points = samples(candidate.geometry.coordinates)
            covered = (
                bool(points)
                and not catalogue.partial
                and (arrival <= datetime.now(UTC) + timedelta(hours=24))
            )
            encounter = None
            description = None
            for point, fraction in points:
                covered = covered and any(inside(point) for inside in districts)
                at = departure + timedelta(seconds=candidate.duration * fraction)
                for event, inside in warnings:
                    if event.starts_at <= at and (event.ends_at is None or at < event.ends_at):
                        if inside(point):
                            encounter = at
                            description = event.description or event.type.value
                            break
                if encounter is not None:
                    break
            weather: Literal["severe", "no-severe-found", "unknown"] = "unknown"
            if encounter is not None:
                weather = "severe"
            elif covered:
                weather = "no-severe-found"
            routes.append(
                RouteResult(
                    **candidate.model_dump(),
                    arrival_at=arrival,
                    weather=weather,
                    warning=description,
                    encounter_at=encounter,
                )
            )
        suggested = None
        if routes[0].weather == "severe":
            suggested = next(
                (
                    index
                    for index, route in enumerate(routes[1:], 1)
                    if route.weather == "no-severe-found"
                ),
                None,
            )
        return TripResult(routes=routes, suggested_index=suggested)
