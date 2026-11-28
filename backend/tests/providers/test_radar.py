import asyncio
import json
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest

from stormwatch.providers.base import (
    ProviderAuthenticationError,
    ProviderCoverageUnavailable,
    ProviderLicenseRestricted,
    ProviderResponseInvalid,
    ProviderUnavailable,
    RadarProvider,
    TimeWindow,
)
from stormwatch.providers.http import ProviderThrottled
from stormwatch.providers.radar.adapter import RainViewerRadarProvider

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures/providers/rainviewer-weather-maps.json"
BULGARIA = (22.0, 41.0, 29.0, 45.0)
NOW = datetime(2026, 11, 28, 9, 0, tzinfo=UTC)
WINDOW = TimeWindow(NOW - timedelta(hours=2), NOW)


def payload() -> dict:
    return json.loads(FIXTURE.read_text())


def run_frames(transport, *, window=WINDOW, region=BULGARIA, confirmed=True, **options):
    async def frames():
        async with httpx.AsyncClient(transport=httpx.MockTransport(transport)) as client:
            provider: RadarProvider = RainViewerRadarProvider(
                client, deployment_terms_confirmed=confirmed, clock=lambda: NOW, **options
            )
            return await provider.radar_frames(region, window)

    return asyncio.run(frames())


def test_maps_observed_frames_in_time_order() -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        assert request.url == "https://api.rainviewer.com/public/weather-maps.json"
        assert request.headers["accept-encoding"] == "identity"
        return httpx.Response(200, json=payload())

    frames = run_frames(respond)
    times = [frame.observed_at for frame in frames]
    assert times == [datetime(2026, 11, 28, 8, minute, tzinfo=UTC) for minute in range(0, 60, 10)]
    latest = frames[-1]
    assert latest.id == "rainviewer-1795855800"
    assert latest.valid_at is None and latest.expires_at is None
    assert latest.format == "RASTER" and latest.crs == "EPSG:3857"
    assert latest.bbox == BULGARIA
    assert latest.tile_url_template == (
        "https://tilecache.rainviewer.com/v2/radar/1795855800/256/{z}/{x}/{y}/2/1_1.png"
    )
    assert latest.source.provider == "RainViewer"
    assert latest.source.observed_at == latest.observed_at
    assert latest.source.retrieved_at == NOW
    assert "RainViewer" in latest.source.attribution
    assert [frame.stale for frame in frames] == [True, True, True, False, False, False]


def test_never_exposes_nowcast_frames() -> None:
    frames = run_frames(
        lambda _: httpx.Response(200, json=payload()),
        window=TimeWindow(NOW - timedelta(hours=2), NOW + timedelta(hours=2)),
    )
    assert all("nowcast" not in (frame.tile_url_template or "") for frame in frames)
    assert max(frame.observed_at for frame in frames if frame.observed_at) < NOW


def test_orders_and_deduplicates_unsorted_catalog() -> None:
    response = payload()
    past = response["radar"]["past"]
    response["radar"]["past"] = [past[3], past[0], past[3], past[1]]
    frames = run_frames(lambda _: httpx.Response(200, json=response))
    assert [frame.id for frame in frames] == [
        "rainviewer-1795852800",
        "rainviewer-1795853400",
        "rainviewer-1795854600",
    ]


def test_filters_to_requested_window() -> None:
    window = TimeWindow(
        datetime(2026, 11, 28, 8, 10, tzinfo=UTC), datetime(2026, 11, 28, 8, 30, tzinfo=UTC)
    )
    frames = run_frames(lambda _: httpx.Response(200, json=payload()), window=window)
    assert [frame.observed_at.minute for frame in frames if frame.observed_at] == [10, 20, 30]
    early = TimeWindow(NOW - timedelta(days=1), NOW - timedelta(hours=20))
    assert run_frames(lambda _: httpx.Response(200, json=payload()), window=early) == []


def test_clips_region_to_web_mercator_extent() -> None:
    frames = run_frames(
        lambda _: httpx.Response(200, json=payload()), region=(-10.0, 60.0, 10.0, 89.0)
    )
    assert frames[0].bbox[3] == pytest.approx(85.0511287798)


def test_reports_missing_frames_as_coverage_unavailable() -> None:
    response = payload()
    response["radar"]["past"] = []
    with pytest.raises(ProviderCoverageUnavailable):
        run_frames(lambda _: httpx.Response(200, json=response))


@pytest.mark.parametrize(
    "corrupt",
    [
        lambda response: response["radar"]["past"][0].pop("time"),
        lambda response: response["radar"]["past"][0].update(time="1795852800"),
        lambda response: response["radar"]["past"][0].update(path="/v2/radar/../../x"),
        lambda response: response["radar"]["past"][0].update(path="https://evil.invalid/x"),
        lambda response: response.update(host="http://tilecache.rainviewer.com"),
        lambda response: response.pop("radar"),
        lambda response: response["radar"]["past"].append(
            {"time": 1795860000, "path": "/v2/radar/1795860000"}
        ),
    ],
)
def test_rejects_drifted_or_untrustworthy_catalog(corrupt) -> None:
    response = payload()
    corrupt(response)
    with pytest.raises(ProviderResponseInvalid):
        run_frames(lambda _: httpx.Response(200, json=response))


def test_rejects_malformed_json() -> None:
    with pytest.raises(ProviderResponseInvalid):
        run_frames(lambda _: httpx.Response(200, content=b"{truncated"))


@pytest.mark.parametrize(
    ("status", "error"),
    [
        (401, ProviderAuthenticationError),
        (403, ProviderAuthenticationError),
        (404, ProviderResponseInvalid),
        (500, ProviderUnavailable),
        (503, ProviderUnavailable),
    ],
)
def test_classifies_http_failures(status, error) -> None:
    with pytest.raises(error):
        run_frames(lambda _: httpx.Response(status, text="upstream detail"))


def test_exposes_retry_after_on_rate_limit() -> None:
    with pytest.raises(ProviderThrottled) as failure:
        run_frames(lambda _: httpx.Response(429, headers={"Retry-After": "30"}))
    assert failure.value.retry_after_seconds == 30


@pytest.mark.parametrize("failure", [httpx.ReadTimeout, httpx.ConnectError])
def test_classifies_transport_failures(failure) -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        raise failure("dns detail must not leak", request=request)

    with pytest.raises(ProviderUnavailable) as error:
        run_frames(respond)
    assert "dns detail" not in str(error.value)


def test_total_timeout_bounds_a_slow_response() -> None:
    async def respond(_request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(1)
        return httpx.Response(200, json=payload())

    with pytest.raises(ProviderUnavailable):
        run_frames(respond, timeout_seconds=0.01)


def test_requires_confirmed_terms_before_contacting_provider() -> None:
    def unexpected(_request: httpx.Request) -> httpx.Response:
        pytest.fail("Unconfirmed terms must not reach RainViewer")

    with pytest.raises(ProviderLicenseRestricted):
        run_frames(unexpected, confirmed=False)


@pytest.mark.parametrize(
    ("region", "window"),
    [
        ((29.0, 41.0, 22.0, 45.0), WINDOW),
        ((22.0, 41.0, 29.0, 95.0), WINDOW),
        (BULGARIA, TimeWindow(NOW, NOW - timedelta(minutes=1))),
        (BULGARIA, TimeWindow(NOW.replace(tzinfo=None), NOW)),
    ],
)
def test_rejects_invalid_inputs_without_contacting_provider(region, window) -> None:
    def unexpected(_request: httpx.Request) -> httpx.Response:
        pytest.fail("Invalid input must not reach RainViewer")

    with pytest.raises(ValueError):
        run_frames(unexpected, region=region, window=window)


@pytest.mark.skipif(
    os.environ.get("STORMWATCH_TEST_RAINVIEWER_LIVE") != "1",
    reason="Explicit opt-in for one RainViewer catalog request (100 requests/IP/minute limit)",
)
def test_rainviewer_live_catalog() -> None:
    async def smoke() -> None:
        now = datetime.now(UTC)
        async with httpx.AsyncClient() as client:
            provider = RainViewerRadarProvider(client, deployment_terms_confirmed=True)
            frames = await provider.radar_frames(
                BULGARIA, TimeWindow(now - timedelta(hours=3), now)
            )
        assert frames
        assert frames == sorted(frames, key=lambda frame: frame.observed_at or now)
        assert all(frame.observed_at and frame.observed_at <= now for frame in frames)

    asyncio.run(smoke())
