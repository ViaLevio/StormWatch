import os
from dataclasses import dataclass, field
from pathlib import Path


def fixture_directory() -> Path:
    configured = os.environ.get("STORMWATCH_FIXTURE_DIR")
    if configured:
        return Path(configured)
    return Path(__file__).resolve().parents[4] / "contracts" / "examples"


@dataclass(frozen=True)
class Settings:
    fixture_dir: Path = field(default_factory=fixture_directory)
    database_url: str | None = field(
        default_factory=lambda: os.environ.get("STORMWATCH_DATABASE_URL") or None, repr=False
    )
    admin_token: str | None = field(
        default_factory=lambda: os.environ.get("STORMWATCH_ADMIN_TOKEN") or None, repr=False
    )
    redis_url: str | None = field(
        default_factory=lambda: os.environ.get("STORMWATCH_REDIS_URL") or None, repr=False
    )
    cache_key: str | None = field(
        default_factory=lambda: os.environ.get("STORMWATCH_CACHE_KEY") or None, repr=False
    )
    cache_namespace: str = field(
        default_factory=lambda: os.environ.get("STORMWATCH_CACHE_NAMESPACE") or "fixture"
    )
    export_telemetry: bool = field(
        default_factory=lambda: bool(os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT"))
    )
    live_forecasts: bool = field(
        default_factory=lambda: os.environ.get("STORMWATCH_LIVE_FORECASTS") == "1"
    )
    live_hazard_map: bool = field(
        default_factory=lambda: os.environ.get("STORMWATCH_LIVE_HAZARD_MAP") == "1"
    )

    sentinel_client_id: str | None = field(
        default_factory=lambda: os.environ.get("STORMWATCH_SENTINEL_CLIENT_ID"), repr=False
    )
    sentinel_client_secret: str | None = field(
        default_factory=lambda: os.environ.get("STORMWATCH_SENTINEL_CLIENT_SECRET"), repr=False
    )

    valhalla_url: str | None = field(
        default_factory=lambda: os.environ.get("STORMWATCH_VALHALLA_URL")
    )

    local_radar: bool = field(
        default_factory=lambda: os.environ.get("STORMWATCH_LOCAL_RADAR") == "1"
    )

    live_geocolour: bool = field(
        default_factory=lambda: os.environ.get("STORMWATCH_LIVE_GEOCOLOUR") == "1"
    )
