import asyncio
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest

from stormwatch.geo.tiles import tile_bounds_mercator
from stormwatch.providers.base import (
    ProviderAuthenticationError,
    ProviderCoverageUnavailable,
    ProviderLicenseRestricted,
    ProviderResponseInvalid,
    ProviderUnavailable,
    SatelliteProvider,
    TimeWindow,
)
from stormwatch.providers.eumetsat.adapter import EumetsatSatelliteProvider
from stormwatch.providers.eumetsat.products import parse_duration, parse_time_dimension
from stormwatch.providers.http import ProviderThrottled

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures/providers/eumetsat-wms-capabilities.xml"
PRODUCT = "mtg_fd:rgb_geocolour"
BULGARIA = (22.0, 41.0, 29.0, 45.0)
NOW = datetime(2026, 11, 28, 9, 0, tzinfo=UTC)
WINDOW = TimeWindow(datetime(2026, 11, 28, 7, 55, tzinfo=UTC), NOW)
BRIDGE = "/api/v1/weather/tiles/satellite/{frame}/{z}/{x}/{y}.png"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
SOFIA_TILE = (7, 72, 47)


def capabilities() -> bytes:
    return FIXTURE.read_bytes()


def serve(capabilities_body: bytes | None = None, tile: httpx.Response | None = None):
    requests: list[httpx.Request] = []

    def respond(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        kind = request.url.params["request"]
        if kind == "GetCapabilities":
            return httpx.Response(
                200,
                content=capabilities_body or capabilities(),
                headers={"content-type": "text/xml"},
            )
        assert kind == "GetMap"
        return tile or httpx.Response(200, content=PNG, headers={"content-type": "image/png"})

    return respond, requests


def run(transport, call, *, confirmed=True, **options):
    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(transport)) as client:
            provider = EumetsatSatelliteProvider(
                client, deployment_terms_confirmed=confirmed, clock=lambda: NOW, **options
            )
            return await call(provider)

    return asyncio.run(go())


def frames(transport, region=BULGARIA, window=WINDOW, **options):
    return run(transport, lambda p: p.frames(PRODUCT, region, window), **options)


def test_lists_supported_product() -> None:
    def unexpected(_request: httpx.Request) -> httpx.Response:
        pytest.fail("Listing products must not contact EUMETSAT")

    async def products(provider: SatelliteProvider):
        return await provider.products()

    (product,) = run(unexpected, products)
    assert product.id == PRODUCT
    assert "GeoColour" in product.title


def test_builds_timestamped_frames_from_advertised_catalog() -> None:
    respond, requests = serve()
    result = frames(respond, tile_url_template=BRIDGE)
    assert [frame.observed_at for frame in result] == [
        datetime(2026, 11, 28, 8, minute, tzinfo=UTC) for minute in (0, 10, 20, 30)
    ]
    latest = result[-1]
    assert latest.id == "eumetsat-mtg-fd-rgb-geocolour-20261128T083000Z"
    assert latest.format == "RASTER" and latest.crs == "EPSG:3857"
    assert latest.bbox == BULGARIA
    assert latest.tile_url_template == (
        "/api/v1/weather/tiles/satellite/eumetsat-mtg-fd-rgb-geocolour-20261128T083000Z"
        "/{z}/{x}/{y}.png"
    )
    assert latest.endpoint is None and latest.valid_at is None and latest.expires_at is None
    assert latest.source.provider == "EUMETSAT"
    assert latest.source.observed_at == latest.observed_at
    assert latest.source.retrieved_at == NOW
    assert latest.source.attribution == "EUMETSAT, NASA"
    assert [frame.stale for frame in result] == [True, True, False, False]
    (request,) = requests
    assert request.url.host == "view.eumetsat.int"
    assert dict(request.url.params) == {
        "service": "WMS",
        "version": "1.3.0",
        "request": "GetCapabilities",
    }


def test_without_bridge_exposes_credential_free_wms_template() -> None:
    respond, _ = serve()
    latest = frames(respond)[-1]
    assert latest.tile_url_template is None
    endpoint = latest.endpoint or ""
    assert endpoint.endswith("&bbox={bbox-epsg-3857}")
    query = parse_qs(urlsplit(endpoint.removesuffix("&bbox={bbox-epsg-3857}")).query)
    assert query["layers"] == [PRODUCT]
    assert query["time"] == ["2026-11-28T08:30:00Z"]
    assert query["crs"] == ["EPSG:3857"]
    assert query["width"] == query["height"] == ["256"]
    assert not {"token", "access_token", "apikey", "key"} & set(query)


def test_clips_frame_bounds_to_product_coverage() -> None:
    respond, _ = serve()
    (frame, *_) = frames(respond, region=(70.0, 70.0, 100.0, 80.0))
    assert frame.bbox == pytest.approx((70.0, 70.0, 81.2807235717773, 77.3563919067383))


def test_caps_frame_count_to_latest_times() -> None:
    respond, _ = serve()
    result = frames(respond, window=TimeWindow(NOW - timedelta(days=3), NOW))
    assert len(result) == 142
    assert result[0].observed_at == datetime(2026, 11, 27, 9, tzinfo=UTC)
    assert result[-1].observed_at == datetime(2026, 11, 28, 8, 30, tzinfo=UTC)


def test_window_after_latest_frame_has_no_frames() -> None:
    respond, _ = serve()
    assert frames(respond, window=TimeWindow(NOW, NOW + timedelta(hours=1))) == []


def test_caches_capabilities_within_ttl() -> None:
    respond, requests = serve()

    async def twice(provider):
        await provider.frames(PRODUCT, BULGARIA, WINDOW)
        return await provider.frames(PRODUCT, BULGARIA, WINDOW)

    run(respond, twice)
    assert len(requests) == 1


@pytest.mark.parametrize(
    ("product", "region"),
    [(PRODUCT, (130.0, 30.0, 140.0, 40.0)), ("mtg_fd:unknown", BULGARIA)],
)
def test_reports_unsupported_coverage(product, region) -> None:
    respond, _ = serve()
    with pytest.raises(ProviderCoverageUnavailable):
        run(respond, lambda p: p.frames(product, region, WINDOW))


def test_reports_product_missing_from_catalog() -> None:
    respond, _ = serve(capabilities().replace(PRODUCT.encode(), b"mtg_fd:renamed"))
    with pytest.raises(ProviderCoverageUnavailable):
        frames(respond)


@pytest.mark.parametrize(
    "corrupt",
    [
        lambda raw: raw.replace(b'name="time"', b'name="elevation"'),
        lambda raw: raw.replace(b"2026-11-27T09:00:00.000Z/", b"yesterday/"),
        lambda raw: raw.replace(b"/PT10M", b"/PT0M"),
        lambda raw: raw.replace(b"<westBoundLongitude>-81.2777938842773", b"<westBoundLongitude>"),
        lambda raw: raw.replace(b"<?xml", b'<!DOCTYPE x [<!ENTITY a "b">]><?xml'),
        lambda raw: raw[:200],
        lambda raw: raw.replace(b"WMS_Capabilities", b"ServiceExceptionReport"),
    ],
)
def test_rejects_malformed_or_drifted_capabilities(corrupt) -> None:
    respond, _ = serve(corrupt(capabilities()))
    with pytest.raises(ProviderResponseInvalid):
        frames(respond)


@pytest.mark.parametrize(
    ("status", "error"),
    [
        (401, ProviderAuthenticationError),
        (403, ProviderAuthenticationError),
        (429, ProviderThrottled),
        (500, ProviderUnavailable),
        (503, ProviderUnavailable),
    ],
)
def test_classifies_http_failures(status, error) -> None:
    with pytest.raises(error):
        frames(lambda _: httpx.Response(status, headers={"Retry-After": "5"}))


def test_total_timeout_bounds_a_slow_response() -> None:
    async def respond(_request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(1)
        return httpx.Response(200, content=capabilities())

    with pytest.raises(ProviderUnavailable):
        frames(respond, timeout_seconds=0.01)


def test_requires_confirmed_terms_before_contacting_provider() -> None:
    def unexpected(_request: httpx.Request) -> httpx.Response:
        pytest.fail("Unconfirmed terms must not reach EUMETSAT")

    with pytest.raises(ProviderLicenseRestricted):
        frames(unexpected, confirmed=False)


def test_authorizes_only_advertised_frames() -> None:
    respond, _ = serve()
    frame = run(
        respond,
        lambda p: p.authorized_frame(PRODUCT, "eumetsat-mtg-fd-rgb-geocolour-20261128T082000Z"),
    )
    assert frame.observed_at == datetime(2026, 11, 28, 8, 20, tzinfo=UTC)
    assert frame.bbox[3] == pytest.approx(77.3563919067383)
    for unknown in (
        "eumetsat-mtg-fd-rgb-geocolour-20261128T082500Z",
        "eumetsat-mtg-fd-rgb-geocolour-20261128T090000Z",
        "eumetsat-other-20261128T082000Z",
        "../../etc/passwd",
    ):
        with pytest.raises(ProviderCoverageUnavailable):
            run(respond, lambda p, frame_id=unknown: p.authorized_frame(PRODUCT, frame_id))


def test_tile_requests_reprojected_bounds_for_the_frame_time() -> None:
    respond, requests = serve()
    tile = run(
        respond,
        lambda p: p.tile(PRODUCT, "eumetsat-mtg-fd-rgb-geocolour-20261128T083000Z", *SOFIA_TILE),
    )
    assert tile == PNG
    get_map = requests[-1].url.params
    assert get_map["request"] == "GetMap"
    assert get_map["layers"] == PRODUCT
    assert get_map["time"] == "2026-11-28T08:30:00Z"
    assert get_map["crs"] == "EPSG:3857"
    assert (get_map["width"], get_map["height"]) == ("256", "256")
    bbox = [float(value) for value in get_map["bbox"].split(",")]
    assert bbox == pytest.approx(list(tile_bounds_mercator(*SOFIA_TILE)), abs=0.001)


def test_tile_limits_zoom_and_coverage_before_fetching_imagery() -> None:
    respond, requests = serve()
    frame_id = "eumetsat-mtg-fd-rgb-geocolour-20261128T083000Z"
    with pytest.raises(ProviderCoverageUnavailable):
        run(respond, lambda p: p.tile(PRODUCT, frame_id, 9, 288, 189))
    with pytest.raises(ProviderCoverageUnavailable):
        run(respond, lambda p: p.tile(PRODUCT, frame_id, 3, 0, 3))
    assert all(request.url.params["request"] != "GetMap" for request in requests)


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(
            200, content=b"<ServiceExceptionReport/>", headers={"content-type": "text/xml"}
        ),
        httpx.Response(200, content=b"not a png", headers={"content-type": "image/png"}),
    ],
)
def test_tile_rejects_non_png_responses(response) -> None:
    respond, _ = serve(tile=response)
    with pytest.raises(ProviderResponseInvalid):
        run(
            respond,
            lambda p: p.tile(
                PRODUCT, "eumetsat-mtg-fd-rgb-geocolour-20261128T083000Z", *SOFIA_TILE
            ),
        )


def test_parses_instants_and_intervals() -> None:
    series = parse_time_dimension(
        "2026-11-28T08:00:00Z, 2026-11-28T09:00:00Z/2026-11-28T10:00:00Z/PT30M"
    )
    assert [item.period for item in series] == [None, timedelta(minutes=30)]
    assert series[1].contains(datetime(2026, 11, 28, 9, 30, tzinfo=UTC))
    assert not series[1].contains(datetime(2026, 11, 28, 9, 45, tzinfo=UTC))
    assert parse_duration("P1DT1H") == timedelta(days=1, hours=1)
    for bad in ("P", "PT", "10M", "PT0S"):
        with pytest.raises(ValueError):
            parse_duration(bad)


@pytest.mark.skipif(
    os.environ.get("STORMWATCH_TEST_EUMETSAT_LIVE") != "1",
    reason="Explicit opt-in for one capabilities request and one 256 px EUMETView tile",
)
def test_eumetsat_live_bulgaria_frame_and_tile() -> None:
    async def smoke() -> None:
        now = datetime.now(UTC)
        async with httpx.AsyncClient() as client:
            provider = EumetsatSatelliteProvider(
                client, deployment_terms_confirmed=True, tile_url_template=BRIDGE
            )
            result = await provider.frames(
                PRODUCT, BULGARIA, TimeWindow(now - timedelta(hours=2), now)
            )
            assert result
            latest = result[-1]
            assert latest.observed_at and now - latest.observed_at < timedelta(hours=2)
            tile = await provider.tile(PRODUCT, latest.id, *SOFIA_TILE)
        assert tile.startswith(b"\x89PNG\r\n\x1a\n")

    asyncio.run(smoke())
