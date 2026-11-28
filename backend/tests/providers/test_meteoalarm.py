import asyncio
from datetime import UTC, datetime

import httpx

from stormwatch.domain.models import HazardType
from stormwatch.providers.meteoalarm import MeteoAlarmWarnings
from stormwatch.services.weather import WeatherQuery

NOW = datetime(2026, 11, 28, 13, tzinfo=UTC)
SLIVEN = WeatherQuery(42.6817, 26.3228, 10)
SOFIA = WeatherQuery(42.6977, 23.3219, 5)
ENTRY = """
<entry>
  <cap:geocode><valueName>NUTS3</valueName><value>BG342</value></cap:geocode>
  <cap:areaDesc>Sliven</cap:areaDesc>
  <cap:event>Snowfall, ice day!</cap:event>
  <cap:sent>2026-11-28T10:00:00+00:00</cap:sent>
  <cap:expires>2026-11-29T22:00:00+00:00</cap:expires>
  <cap:effective>2026-11-28T12:00:00+00:00</cap:effective>
  <cap:onset>2026-11-28T22:00:00+00:00</cap:onset>
  <cap:severity>Moderate</cap:severity>
  <cap:scope>Public</cap:scope>
  <cap:message_type>Alert</cap:message_type>
  <cap:status>Actual</cap:status>
  <cap:identifier>test-alert-1</cap:identifier>
  <title>Yellow Snow-ice Warning issued for Bulgaria - Sliven</title>
</entry>
"""


def feed(entries: str = "") -> str:
    return f"""
<feed xmlns="http://www.w3.org/2005/Atom" xmlns:cap="urn:oasis:names:tc:emergency:cap:1.2">
  <id>tag:meteoalarm.org,2021-02-19:BG</id>
  <updated>2026-11-28T12:59:00Z</updated>
  {entries}
</feed>
"""


def test_nearby_warning_uses_bulgarian_district_polygon_and_native_severity() -> None:
    async def check() -> None:
        calls = []

        def transport(request: httpx.Request) -> httpx.Response:
            calls.append(request)
            assert request.url.host == "feeds.meteoalarm.org"
            assert not request.url.query
            assert request.headers["Accept"] == "application/atom+xml, */*"
            return httpx.Response(200, text=feed(ENTRY + ENTRY))

        async with httpx.AsyncClient(transport=httpx.MockTransport(transport)) as client:
            adapter = MeteoAlarmWarnings(client, clock=lambda: NOW)
            result = await adapter.warnings(SLIVEN)
            assert result.partial is False
            assert result.stale is False
            assert len(result.features) == 1
            zone = result.features[0]
            assert zone.geometry.type in {"Polygon", "MultiPolygon"}
            assert zone.properties.type == HazardType.SNOW
            assert zone.properties.status == "FORECAST"
            assert zone.properties.starts_at.hour == 22
            assert zone.properties.provider_warning_id == "test-alert-1"
            assert zone.properties.authority_severity == "Moderate"
            assert zone.properties.severity == "MODERATE"
            assert zone.properties.source.source_url == "https://meteoalarm.org"
            assert (await adapter.warnings(SOFIA)).features == []
            assert len(calls) == 1

    asyncio.run(check())


def test_missing_geometry_and_failed_feed_differ_from_valid_empty_feed() -> None:
    async def check() -> None:
        cases = [
            (200, feed(), False),
            (200, feed(ENTRY.replace("BG342", "BG999")), True),
            (200, '<!DOCTYPE feed [<!ENTITY e "content">]>' + feed(), True),
            (503, "", True),
        ]
        for code, body, partial in cases:

            def transport(
                request: httpx.Request, code: int = code, body: str = body
            ) -> httpx.Response:
                return httpx.Response(code, text=body)

            async with httpx.AsyncClient(transport=httpx.MockTransport(transport)) as client:
                result = await MeteoAlarmWarnings(client, clock=lambda: NOW).warnings(SLIVEN)
                assert result.features == []
                assert result.partial == partial
                assert bool(result.unavailable_sources) == partial

    asyncio.run(check())


def test_expired_cancelled_and_test_warnings_are_ignored() -> None:
    async def check() -> None:
        entries = (
            ENTRY.replace("2026-11-29T22:", "2026-11-28T08:")
            + ENTRY.replace(">Alert<", ">Cancel<")
            + ENTRY.replace(">Actual<", ">Test<")
        )
        transport = httpx.MockTransport(lambda request: httpx.Response(200, text=feed(entries)))
        async with httpx.AsyncClient(transport=transport) as client:
            result = await MeteoAlarmWarnings(client, clock=lambda: NOW).warnings(SLIVEN)
            assert result.features == []
            assert not result.partial

    asyncio.run(check())
