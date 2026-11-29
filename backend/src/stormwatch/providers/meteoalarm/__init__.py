"""Read official Bulgarian warning districts from MeteoAlarm’s public Atom feed."""

import asyncio
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import cache
from pathlib import Path
from typing import Literal
from xml.etree import ElementTree

import httpx
from pydantic import TypeAdapter, ValidationError

from stormwatch.domain import models
from stormwatch.geo.intersections import within_radius
from stormwatch.providers.base import ProviderError
from stormwatch.providers.http import fetch
from stormwatch.services.weather import WeatherQuery

FEED_URL = "https://feeds.meteoalarm.org/feeds/meteoalarm-legacy-atom-bulgaria"
SOURCE = "MeteoAlarm"
ISSUER = "National Institute of Meteorology and Hydrology (NIMH), Bulgaria"
ATTRIBUTION = "EUMETNET – MeteoAlarm · District boundaries: geoBoundaries, Wikimedia"
NAMESPACES = {
    "atom": "http://www.w3.org/2005/Atom",
    "cap": "urn:oasis:names:tc:emergency:cap:1.2",
}
TTL = timedelta(minutes=1)
DEFAULT_RADIUS_KM = 25
TITLE = re.compile(r"^(?:Yellow|Orange|Red) (.+?) Warning issued for Bulgaria(?:\s|$)")
TYPES = {
    "wind": models.HazardType.STRONG_WIND,
    "snow-ice": models.HazardType.SNOW,
    "thunderstorm": models.HazardType.THUNDERSTORM,
    "fog": models.HazardType.FOG,
    "high-temperature": models.HazardType.EXTREME_TEMPERATURE,
    "low-temperature": models.HazardType.EXTREME_TEMPERATURE,
    "rain": models.HazardType.HEAVY_RAIN,
    "flooding": models.HazardType.FLOOD,
    "rain-flood": models.HazardType.FLOOD,
}
Severity = Literal["MODERATE", "HIGH", "CRITICAL", "UNKNOWN"]
SEVERITIES: dict[str, Severity] = {
    "moderate": "MODERATE",
    "severe": "HIGH",
    "extreme": "CRITICAL",
}


@dataclass(frozen=True)
class Snapshot:
    retrieved_at: datetime
    features: dict[tuple[str, str, models.HazardType], models.WarningFeature]
    partial: bool


@cache
def district_geometries() -> dict[str, models.Polygon | models.MultiPolygon]:
    adapter = TypeAdapter(dict[str, models.Polygon | models.MultiPolygon])
    return adapter.validate_json(Path(__file__).with_name("districts.json").read_bytes())


def text(element: ElementTree.Element, path: str) -> str:
    return element.findtext(path, "", NAMESPACES).strip()


def timestamp(value: str) -> datetime:
    return TypeAdapter(models.Timestamp).validate_python(value)


def read_feed(content: bytes, now: datetime) -> Snapshot:
    xml = content.decode("utf-8-sig")
    if "<!DOCTYPE" in xml or "<!ENTITY" in xml:
        raise ValueError("MeteoAlarm XML must not contain a document type or entity declarations")
    root = ElementTree.fromstring(xml)
    if root.tag != f"{{{NAMESPACES['atom']}}}feed" or not text(root, "atom:id").endswith(":BG"):
        raise ValueError("Expected a Bulgarian MeteoAlarm Atom feed")
    features: dict[tuple[str, str, models.HazardType], models.WarningFeature] = {}
    partial = False
    for entry in root.findall("atom:entry", NAMESPACES):
        if (
            text(entry, "cap:status") != "Actual"
            or text(entry, "cap:scope") != "Public"
            or text(entry, "cap:message_type") not in {"Alert", "Update"}
        ):
            continue
        try:
            for district, feature in warning_features(entry, now):
                key = (district, feature.properties.provider_warning_id, feature.properties.type)
                existing = features.get(key)
                if (
                    existing is None
                    or existing.properties.issued_at <= feature.properties.issued_at
                ):
                    features[key] = feature
        except (ValidationError, ValueError):
            partial = True
    return Snapshot(now, features, partial)


def warning_features(
    entry: ElementTree.Element, now: datetime
) -> list[tuple[str, models.WarningFeature]]:
    expires = timestamp(text(entry, "cap:expires"))
    if expires <= now:
        return []

    starts = timestamp(text(entry, "cap:onset") or text(entry, "cap:effective"))
    issued = timestamp(text(entry, "cap:sent"))
    identifier = text(entry, "cap:identifier")
    severity = text(entry, "cap:severity")
    match = TITLE.match(text(entry, "atom:title"))
    category = match[1].lower() if match else ""
    hazard_type = TYPES.get(category, models.HazardType.OTHER)
    temperature_kind: Literal["HEAT", "COLD"] | None = None
    if category == "high-temperature":
        temperature_kind = "HEAT"
    elif category == "low-temperature":
        temperature_kind = "COLD"
    if not identifier or not severity:
        raise ValueError("MeteoAlarm warning is missing required CAP metadata")
    event = text(entry, "cap:event")
    area = text(entry, "cap:areaDesc")
    districts = {
        text(item, "atom:value")
        for item in entry.findall("cap:geocode", NAMESPACES)
        if text(item, "atom:valueName").upper() == "NUTS3"
    }
    known_districts = district_geometries()
    if not districts or not districts <= known_districts.keys():
        raise ValueError("MeteoAlarm warning references an unknown Bulgarian district")

    source = models.SourceMetadata(
        provider=SOURCE,
        product="Bulgaria official warnings",
        retrieved_at=now,
        issued_at=issued,
        attribution=ATTRIBUTION,
        source_url="https://meteoalarm.org",
    )
    result = []
    for district in sorted(districts):
        geometry = known_districts[district]
        warning = models.OfficialWarning(
            id=f"meteoalarm:{identifier}:{district}:{hazard_type.value}",
            type=hazard_type,
            temperature_kind=temperature_kind,
            status="FORECAST" if starts > now else "ACTIVE",
            severity=SEVERITIES.get(severity.lower(), "UNKNOWN"),
            origin="OFFICIAL",
            geometry=geometry,
            issued_at=issued,
            starts_at=starts,
            ends_at=expires,
            source=source,
            description=f"{area}: {event}" if area and event else event or area or None,
            provider_warning_id=identifier,
            issuer=ISSUER,
            authority_severity=severity,
        )
        result.append(
            (
                district,
                models.WarningFeature(
                    type="Feature",
                    geometry=geometry,
                    properties=warning,
                ),
            )
        )
    return result


def response(
    features: list[models.WarningFeature], *, partial: bool = False
) -> models.WarningResponse:
    return models.WarningResponse(
        type="FeatureCollection",
        features=features,
        stale=False,
        partial=partial,
        unavailable_sources=[SOURCE] if partial else [],
    )


class MeteoAlarmWarnings:
    def __init__(
        self, client: httpx.AsyncClient, *, clock: Callable[[], datetime] | None = None
    ) -> None:
        self._client = client
        self._clock = clock or (lambda: datetime.now(UTC))
        self._lock = asyncio.Lock()
        self._snapshot: Snapshot | None = None

    async def warnings(self, query: WeatherQuery) -> models.WarningResponse:
        now = self._clock()
        point = (query.longitude, query.latitude)
        radius = query.radius_km if query.radius_km is not None else DEFAULT_RADIUS_KM
        nearby = {
            district
            for district, geometry in district_geometries().items()
            if within_radius(geometry, point, radius)
        }
        if not nearby:
            return response([], partial=True)

        try:
            snapshot = await self._current_snapshot()
        except (ProviderError, ElementTree.ParseError, ValueError):
            return response([], partial=True)

        features = []
        for (district, _, _), feature in snapshot.features.items():
            event = feature.properties
            if district not in nearby or (event.ends_at is not None and event.ends_at <= now):
                continue
            if query.at is not None and not (
                event.starts_at <= query.at and (event.ends_at is None or query.at < event.ends_at)
            ):
                continue
            status = "FORECAST" if event.starts_at > now else "ACTIVE"
            features.append(
                feature.model_copy(
                    update={
                        "properties": event.model_copy(update={"status": status}),
                    }
                )
            )
        return response(features, partial=snapshot.partial)

    async def route_warnings(self) -> models.WarningResponse:
        try:
            snapshot = await self._current_snapshot()
        except (ProviderError, ElementTree.ParseError, ValueError):
            return response([], partial=True)
        return response(list(snapshot.features.values()), partial=snapshot.partial)

    async def _current_snapshot(self) -> Snapshot:
        async with self._lock:
            now = self._clock()
            if self._snapshot is None or now - self._snapshot.retrieved_at >= TTL:
                body = await fetch(
                    self._client,
                    FEED_URL,
                    provider=SOURCE,
                    params={},
                    # The legacy endpoint returns 406 for an XML-only Accept header.
                    accept="application/atom+xml, */*",
                    timeout_seconds=5,
                    max_bytes=1024 * 1024,
                    now=now,
                )
                self._snapshot = read_feed(body.content, now)
            return self._snapshot
