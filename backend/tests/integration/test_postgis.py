import asyncio
import hashlib
import json
import os
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from uuid import UUID

import httpx
import pytest
from alembic import command
from alembic.config import Config
from jsonschema import Draft202012Validator, FormatChecker
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import InMemoryMetricReader
from opentelemetry.sdk.trace import TracerProvider
from sqlalchemy import Engine, create_engine, func, inspect, select
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from stormwatch.config.settings import Settings
from stormwatch.domain import models as domain
from stormwatch.main import create_app
from stormwatch.persistence import models as records
from stormwatch.persistence.database import make_engine
from stormwatch.persistence.repositories import (
    AlertPreferenceRepository,
    DeviceRepository,
    HazardRepository,
    IngestionRunRepository,
    LocationRepository,
    NotificationRepository,
    OfficialWarningRepository,
    WeatherProductRepository,
)
from stormwatch.runtime.ingestion import (
    Feed,
    IngestionRunner,
    PostgresIngestionLock,
    PostgresRunReporter,
    RunContext,
    RunOutcome,
)
from stormwatch.runtime.telemetry import RuntimeTelemetry

ROOT = Path(__file__).resolve().parents[3]
EXAMPLES = ROOT / "contracts" / "examples"
SOFIA = (23.4, 42.55)
NOW = datetime(2026, 11, 28, 12, tzinfo=UTC)


@pytest.fixture(scope="module")
def database() -> Iterator[Engine]:
    url = os.environ.get("STORMWATCH_TEST_DATABASE_URL")
    if not url:
        pytest.skip("STORMWATCH_TEST_DATABASE_URL is required for PostGIS integration tests")
    name = make_url(url).database
    if name is None or not name.endswith("_test"):
        pytest.fail("Use an empty database with a name ending in _test")
    engine = make_engine(url)
    config = Config(str(ROOT / "backend" / "alembic.ini"))
    try:
        existing = set(inspect(engine).get_table_names())
        if existing - {"spatial_ref_sys", "alembic_version"}:
            pytest.fail("PostGIS integration tests need an empty application database")
        with pytest.MonkeyPatch.context() as env:
            env.setenv("STORMWATCH_DATABASE_URL", url)
            command.upgrade(config, "head")
            try:
                command.check(config)
                yield engine
            finally:
                command.downgrade(config, "base")
                assert not (
                    set(inspect(engine).get_table_names()) & set(records.Base.metadata.tables)
                )
                assert "spatial_ref_sys" in inspect(engine).get_table_names()
    finally:
        engine.dispose()


@pytest.fixture
def session(database: Engine) -> Iterator[Session]:
    with Session(database) as session:
        yield session
        session.rollback()


def example(filename: str) -> dict:
    return json.loads((EXAMPLES / filename).read_bytes())


def hazard() -> domain.WeatherHazard:
    return domain.WeatherHazard.model_validate(example("hazards.json")["hazards"][0])


def test_migration_schema_and_indexes(database: Engine) -> None:
    schema = inspect(database)
    assert set(records.Base.metadata.tables) <= set(schema.get_table_names())
    indexes = {index["name"]: index for index in schema.get_indexes("weather_hazards")}
    for name in ("ix_weather_hazards_area", "ix_weather_hazards_bbox"):
        assert indexes[name]["dialect_options"]["postgresql_using"] == "gist"
    assert "ix_weather_hazards_validity" in indexes
    unique = schema.get_unique_constraints("weather_hazards")
    assert ["provider", "product", "provider_item_id"] in [row["column_names"] for row in unique]


def test_point_radius_bounds_and_time_queries(session: Session) -> None:
    store = HazardRepository(session)
    item = hazard()
    assert store.put("rain-01", item)
    assert store.get(item.id) == item
    assert store.covering(SOFIA, at=NOW) == [item]
    assert store.covering((0, 0)) == []
    assert store.covering(SOFIA, at=NOW - timedelta(hours=1)) == []
    assert store.nearby((22.95, 42.52), 5) == []
    assert store.nearby((22.95, 42.52), 20) == [item]
    assert store.in_bounds((23.3, 42.5, 23.5, 42.6)) == [item]
    assert store.in_bounds((10, 40, 11, 41)) == []


def test_antimeridian_and_multipolygon_queries(session: Session) -> None:
    store = HazardRepository(session)
    item = hazard().model_copy(
        update={
            "id": "dateline",
            "geometry": domain.MultiPolygon(
                type="MultiPolygon",
                coordinates=[
                    [[(179.4, 0), (179.8, 0), (179.8, 1), (179.4, 1), (179.4, 0)]],
                    [[(-179.99, 0), (-179.8, 0), (-179.8, 1), (-179.99, 1), (-179.99, 0)]],
                ],
            ),
        }
    )
    assert store.put("dateline", item)
    assert store.covering((-179.9, 0.5)) == [item]
    assert store.covering((179.5, 0.5)) == [item]
    assert store.in_bounds((179.1, -1, -179.1, 2)) == [item]
    assert store.in_bounds((-179, -1, 179, 2)) == []
    assert store.nearby((179.99, 0.5), 4) == [item]


def test_deduplication_and_out_of_order_provider_data(session: Session) -> None:
    store = HazardRepository(session)
    item = hazard()
    assert store.put("rain-01", item)
    newer = item.model_copy(
        update={
            "description": "newer payload",
            "source": item.source.model_copy(update={"retrieved_at": NOW}),
        }
    )
    assert store.put("rain-01", newer)
    assert not store.put("rain-01", item)
    assert not store.put("rain-01", newer.model_copy(update={"id": "different-id"}))
    assert store.get(item.id) == newer
    assert session.scalar(select(func.count()).select_from(records.HazardRecord)) == 1
    warning = domain.OfficialWarning.model_validate(
        example("warnings.geojson")["features"][0]["properties"]
    )
    warnings = OfficialWarningRepository(session)
    assert warnings.put(warning)
    assert warnings.get(warning.id) == warning
    assert warning.authority_severity != warning.severity


def test_installation_scoping_and_delete_cascade(session: Session) -> None:
    devices = DeviceRepository(session)
    locations = LocationRepository(session)
    preferences = AlertPreferenceRepository(session)
    delivery = NotificationRepository(session)
    first = devices.register("IOS", "synthetic-hash-1")
    second = devices.register("ANDROID", "synthetic-hash-2")
    assert devices.by_installation_key("synthetic-hash-1") == first
    assert devices.set_push_token(first.id, "synthetic-token")
    locations.put(first.id, SOFIA, 10, NOW.astimezone(timezone(timedelta(hours=2))))
    stored = locations.get(first.id)
    assert stored is not None
    assert stored.position == SOFIA and stored.consented_at == NOW
    assert stored.consented_at.utcoffset() == timedelta(0)
    assert stored.updated_at.utcoffset() == timedelta(0)
    assert locations.get(second.id) is None
    preferences.put(first.id, True, [domain.HazardType.FOG, domain.HazardType.FOG])
    preference = preferences.get(first.id)
    assert preference is not None and preference.hazard_types == ["FOG"]
    preferences.put(first.id, False, [])
    assert not preference.enabled
    assert preferences.get(second.id) is None
    notification_id = delivery.enqueue(first.id, "fixture-warning")
    assert notification_id is not None
    assert delivery.enqueue(first.id, "fixture-warning") is None
    with pytest.raises(IntegrityError), session.begin_nested():
        devices.register("IOS", "synthetic-hash-1")
    devices.delete(first.id)
    assert locations.get(first.id) is None
    assert preferences.get(first.id) is None
    assert session.scalar(select(func.count()).select_from(records.AlertPreference)) == 0
    assert session.scalar(select(func.count()).select_from(records.NotificationDelivery)) == 0
    assert devices.by_installation_key("synthetic-hash-2") == second


def test_observations_layers_and_ingestion_records(session: Session) -> None:
    products = WeatherProductRepository(session)
    observation = domain.Observation.model_validate(example("current.json")["observation"])
    forecast = domain.Forecast.model_validate(example("forecast.json")["forecasts"][0])
    observation_id = products.put_conditions("observation", SOFIA, observation)
    forecast_id = products.put_conditions("forecast", SOFIA, forecast)
    assert observation_id is not None and forecast_id is not None
    assert products.put_conditions("observation", SOFIA, forecast) is None
    assert products.conditions(observation_id) == observation
    assert products.conditions(forecast_id) == forecast
    layer = domain.WeatherLayer.model_validate(example("weather-layers.json")["layers"][0])
    frame = layer.frames[0]
    frame_id = products.put_layer_frame(layer.id, frame)
    assert frame_id is not None
    assert products.put_layer_frame(layer.id, frame) == frame_id
    assert products.layer_frame(frame_id) == frame
    runs = IngestionRunRepository(session)
    run_id = runs.start("fixture", "forecast")
    assert runs.finish(run_id, "SUCCEEDED")
    assert not runs.finish(run_id, "FAILED", "fixture")
    run = session.get(records.ProviderIngestionRun, run_id)
    assert run is not None and run.finished_at is not None
    assert run.status == "SUCCEEDED" and run.finished_at >= run.started_at


def test_installation_routes_are_transactional_and_isolated(database: Engine) -> None:
    app = create_app(
        Settings(
            database_url=database.url.render_as_string(hide_password=False),
            admin_token="fixture-admin-for-route-tests",
        )
    )
    devices_url = "/api/v1/devices"
    location_url = "/api/v1/locations/current"
    prefs_url = "/api/v1/preferences"
    request_body = example("location-update.json")
    contract = json.loads((ROOT / "contracts" / "openapi.yaml").read_text())

    def validate_response(path: str, method: str, response: httpx.Response) -> None:
        definition = contract["paths"][path][method]["responses"][str(response.status_code)]
        if response.status_code != 204:
            schema = definition["content"]["application/json"]["schema"]
            Draft202012Validator(
                {**schema, "components": contract["components"]}, format_checker=FormatChecker()
            ).validate(response.json())

    async def check() -> None:
        async with (
            app.router.lifespan_context(app),
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test"
            ) as http,
        ):
            assert (await http.get("/ready")).status_code == 200
            registrations = [
                await http.post(
                    devices_url, json={"platform": "IOS", "pushToken": "synthetic-apns"}
                )
                for _ in range(2)
            ]
            assert registrations[0].json()["deviceId"] != registrations[1].json()["deviceId"]
            for result in registrations:
                assert result.status_code == 201, result.text
                assert result.headers["cache-control"] == "no-store"
                validate_response(devices_url, "post", result)
            first, second = [
                {"Authorization": f"Bearer {result.json()['installationToken']}"}
                for result in registrations
            ]
            first_id = registrations[0].json()["deviceId"]
            denied = await http.get(location_url, headers={"Authorization": f"Bearer {first_id}"})
            assert denied.status_code == 401
            assert denied.headers["www-authenticate"] == "Bearer"
            assert denied.headers["x-request-id"] == denied.json()["requestId"]
            validate_response(location_url, "get", denied)
            for consent in (False, 1, "true"):
                invalid = await http.put(
                    location_url, headers=first, json={**request_body, "consent": consent}
                )
                assert invalid.status_code == 422
            created = await http.put(location_url, headers=first, json=request_body)
            assert created.status_code == 200
            validate_response(location_url, "put", created)
            assert (await http.get(location_url, headers=second)).status_code == 404
            impersonation = await http.put(
                location_url, headers=second, json={**request_body, "deviceId": first_id}
            )
            assert impersonation.status_code == 422
            own_location = await http.get(location_url, headers=first)
            assert own_location.json() == created.json()
            updated_location = await http.put(
                location_url, headers=first, json={**request_body, "radiusKm": 50}
            )
            assert updated_location.json()["consentedAt"] == created.json()["consentedAt"]
            assert updated_location.json()["radiusKm"] == 50
            assert (await http.get(prefs_url)).status_code == 401
            prefs = await http.put(prefs_url, headers=first, json=example("alert-preferences.json"))
            assert prefs.status_code == 200
            validate_response(prefs_url, "put", prefs)
            assert (await http.get(prefs_url, headers=second)).json() == {
                "enabled": False,
                "hazardTypes": [],
            }
            assert (await http.get(prefs_url, headers=first)).json() == prefs.json()
            assert (
                await http.put(prefs_url, headers=first, json={"hazardTypes": ["FOG", "FOG"]})
            ).status_code == 422
            revoked = await http.delete(location_url, headers=first)
            assert revoked.status_code == 204 and not revoked.content
            assert (await http.get(location_url, headers=first)).status_code == 404
            assert (await http.delete(location_url, headers=first)).status_code == 204
            invalid_update = await http.post(
                devices_url, headers={"Authorization": "Basic forged"}, json={"platform": "IOS"}
            )
            assert invalid_update.status_code == 401
            mismatch = await http.post(devices_url, headers=first, json={"platform": "ANDROID"})
            assert mismatch.status_code == 409
            refreshed = await http.post(
                devices_url, headers=first, json={"platform": "IOS", "pushToken": None}
            )
            assert refreshed.status_code == 200
            assert refreshed.json()["deviceId"] == first_id
            assert refreshed.json()["installationToken"] is None
            with Session(database) as lookup:
                row = lookup.get(records.Device, UUID(first_id))
                assert row is not None
                token = registrations[0].json()["installationToken"]
                assert row.installation_key_hash == hashlib.sha256(token.encode()).hexdigest()
                assert row.push_token is None

    asyncio.run(check())


def test_admin_reports_run_health_without_exposing_run_errors(database: Engine) -> None:
    now = datetime.now(UTC)
    with Session(database) as session, session.begin():
        session.add_all(
            [
                records.ProviderIngestionRun(
                    provider="fixture",
                    product="fresh",
                    status="SUCCEEDED",
                    started_at=now - timedelta(minutes=10),
                    finished_at=now - timedelta(minutes=9),
                ),
                records.ProviderIngestionRun(
                    provider="fixture",
                    product="fresh",
                    status="FAILED",
                    started_at=now - timedelta(minutes=5),
                    finished_at=now - timedelta(minutes=4),
                    error_code="synthetic-redaction-check",
                ),
                records.ProviderIngestionRun(
                    provider="fixture",
                    product="stale",
                    status="SUCCEEDED",
                    started_at=now - timedelta(hours=2),
                    finished_at=now - timedelta(hours=2),
                ),
            ]
        )
    path = "/api/v1/admin/providers/status"
    admin = "fixture-admin-for-provider-tests"
    app = create_app(
        Settings(database_url=database.url.render_as_string(hide_password=False), admin_token=admin)
    )

    async def check() -> None:
        async with (
            app.router.lifespan_context(app),
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test"
            ) as http,
        ):
            assert (await http.get(path)).status_code == 401
            registration = await http.post("/api/v1/devices", json={"platform": "IOS"})
            installation_token = registration.json()["installationToken"]
            unauthorized = await http.get(
                path, headers={"Authorization": f"Bearer {installation_token}"}
            )
            assert unauthorized.status_code == 401
            response = await http.get(path, headers={"Authorization": f"Bearer {admin}"})
            assert response.status_code == 200
            statuses = response.json()["providers"]
            assert [(item["product"], item["status"], item["stale"]) for item in statuses] == [
                ("fresh", "FAILED", False),
                ("stale", "SUCCEEDED", True),
            ]
            assert statuses[0]["lastSuccessAt"] < statuses[0]["startedAt"]
            assert "synthetic-redaction-check" not in response.text
            assert response.headers["cache-control"] == "no-store"

    asyncio.run(check())


def test_scheduled_run_lock_and_reporting(database: Engine, caplog) -> None:
    feed = Feed("a4-fixture", "scheduled")
    runner = IngestionRunner(PostgresIngestionLock(database), PostgresRunReporter(database))

    def execute(context: RunContext) -> None:
        assert context.scheduled_at == NOW
        busy = runner.run_once(feed, NOW, lambda _: pytest.fail("overlapping feed ran"))
        assert busy.outcome is RunOutcome.BUSY and busy.run_id is None

    first = runner.run_once(feed, NOW, execute)
    assert first.outcome is RunOutcome.SUCCEEDED and first.run_id is not None

    def fail(_context: RunContext) -> None:
        raise ValueError("synthetic-secret-must-not-be-logged")

    second = runner.run_once(feed, NOW, fail)
    assert second.outcome is RunOutcome.FAILED and second.run_id is not None
    assert "synthetic-secret-must-not-be-logged" not in caplog.text
    with Session(database) as session:
        rows = dict(
            (record.status, record)
            for record in session.scalars(
                select(records.ProviderIngestionRun).where(
                    records.ProviderIngestionRun.provider == feed.provider
                )
            )
        )
        assert rows["SUCCEEDED"].id == first.run_id
        assert rows["FAILED"].id == second.run_id
        assert rows["FAILED"].error_code == "JOB_FAILED"
    reader = InMemoryMetricReader()
    meters = MeterProvider(metric_readers=[reader])
    traces = TracerProvider()
    try:
        telemetry = RuntimeTelemetry(traces.get_tracer("test"), meters.get_meter("test"))
        telemetry.observe_provider_freshness(database)
        data = reader.get_metrics_data()
        assert data is not None
        (metric,) = data.resource_metrics[0].scope_metrics[0].metrics
        assert metric.name == "stormwatch.provider.last_success.age"
        datapoint = next(
            point
            for point in metric.data.data_points
            if point.attributes["stormwatch.provider"] == feed.provider
        )
        assert 0 <= datapoint.value < 30
    finally:
        meters.shutdown()
        traces.shutdown()


def test_scheduled_run_does_not_use_reporter_pool_for_held_locks(database: Engine) -> None:
    constrained = create_engine(database.url, pool_size=1, max_overflow=0, pool_timeout=0.2)
    try:
        runner = IngestionRunner(
            PostgresIngestionLock(constrained), PostgresRunReporter(constrained)
        )
        result = runner.run_once(Feed("a4-fixture", "single-connection-pool"), NOW, lambda _: None)
        assert result.outcome is RunOutcome.SUCCEEDED
    finally:
        constrained.dispose()
