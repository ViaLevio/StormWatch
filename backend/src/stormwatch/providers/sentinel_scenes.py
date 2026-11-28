"""Discover recent Sentinel-2 scene previews in the public Copernicus catalogue."""

import json
import re
from datetime import UTC, datetime, timedelta

import httpx
from pydantic import BaseModel, Field, ValidationError

from stormwatch.domain.models import ContractModel, Timestamp
from stormwatch.providers.base import ProviderResponseInvalid
from stormwatch.providers.http import fetch

CATALOGUE = "https://stac.dataspace.copernicus.eu/v1/search"
COLLECTION = "sentinel-2-l2a"
LOOKBACK = timedelta(days=30)
LIMIT = 8
THUMBNAIL = re.compile(
    r"https://datahub\.creodias\.eu/odata/v1/Assets\("
    r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}\)/\$value"
)


class SentinelScene(ContractModel):
    id: str = Field(min_length=1, max_length=160)
    captured_at: Timestamp
    scene_cloud_cover: float | None = Field(default=None, ge=0, le=100)
    thumbnail_url: str | None = None


class SentinelObservations(ContractModel):
    latest: SentinelScene | None = None
    clearest: SentinelScene | None = None


class SceneMetadata(BaseModel):
    datetime: Timestamp


def coarse_bounds(latitude: float, longitude: float) -> str:
    lat, lon = round(latitude, 1), round(longitude, 1)
    values = (max(-180, lon - 0.1), max(-90, lat - 0.1), min(180, lon + 0.1), min(90, lat + 0.1))
    return ",".join(f"{value:.1f}" for value in values)


def read_scene(raw: object, start: datetime, end: datetime) -> SentinelScene | None:
    if not isinstance(raw, dict) or raw.get("collection") != COLLECTION:
        return None
    properties = raw.get("properties")
    scene_id = raw.get("id")
    if not isinstance(properties, dict) or not isinstance(scene_id, str):
        return None
    try:
        captured = SceneMetadata.model_validate(properties).datetime
        if not start <= captured <= end:
            return None
        cloud = properties.get("eo:cloud_cover")
        if isinstance(cloud, bool) or not isinstance(cloud, int | float) or not 0 <= cloud <= 100:
            cloud = None
        assets = raw.get("assets")
        asset = assets.get("thumbnail") if isinstance(assets, dict) else None
        href = asset.get("href") if isinstance(asset, dict) else None
        return SentinelScene(
            id=scene_id,
            captured_at=captured,
            scene_cloud_cover=cloud,
            thumbnail_url=href if isinstance(href, str) and THUMBNAIL.fullmatch(href) else None,
        )
    except ValidationError:
        return None


class SentinelScenes:
    def __init__(self, client: httpx.AsyncClient) -> None:
        self.client = client

    async def lookup(
        self, latitude: float, longitude: float, now: datetime | None = None
    ) -> SentinelObservations:
        end = (now or datetime.now(UTC)).replace(microsecond=0)
        start = end - LOOKBACK
        response = await fetch(
            self.client,
            CATALOGUE,
            provider="Copernicus",
            params={
                "collections": COLLECTION,
                "bbox": coarse_bounds(latitude, longitude),
                "limit": str(LIMIT),
                "sortby": "-datetime",
                "datetime": f"{start.isoformat()}/{end.isoformat()}",
                "fields": (
                    "+id,+collection,+properties.datetime,+properties.eo:cloud_cover,"
                    "+assets.thumbnail,-geometry,-links"
                ),
            },
            accept="application/geo+json, application/json",
            timeout_seconds=8,
            max_bytes=512 * 1024,
            now=end,
        )
        try:
            payload = json.loads(response.content)
        except (ValueError, RecursionError):
            raise ProviderResponseInvalid("Invalid Copernicus catalogue response") from None
        if not isinstance(payload, dict) or not isinstance(payload.get("features"), list):
            raise ProviderResponseInvalid("Invalid Copernicus catalogue response")
        scenes = [
            scene
            for raw in payload["features"][:LIMIT]
            if (scene := read_scene(raw, start, end)) is not None
        ]
        if not scenes:
            if payload["features"]:
                raise ProviderResponseInvalid("Copernicus catalogue returned unreadable scenes")
            return SentinelObservations()
        scenes.sort(key=lambda scene: scene.captured_at, reverse=True)
        clearest = min(
            (scene for scene in scenes if scene.scene_cloud_cover is not None),
            key=lambda scene: float(scene.scene_cloud_cover or 0),
            default=None,
        )
        return SentinelObservations(latest=scenes[0], clearest=clearest)
