import asyncio
import json
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest

from stormwatch.providers.base import ProviderResponseInvalid, ProviderUnavailable
from stormwatch.providers.mvr_crashes import (
    DATASET_URI,
    MvrCrashSource,
    adapter,
    parse_crashes,
)
from stormwatch.providers.mvr_crashes import parser as parser_module

FIXTURE = Path(__file__).parents[1] / "fixtures" / "providers" / "mvr-road-crashes.csv"
NOW = datetime(2026, 11, 29, 12, tzinfo=UTC)
RESOURCE = "68ca79a8-116e-459a-8b14-1e7c36a75e35"
HEADER = (
    '"diedcount","injuredcount","participantcount","crashtype","ptp_place",'
    '"ptp_placecharacteristics","ptp_roadclass","year","region","hourofday","dayofweek","month",'
    '"latitude","longitude","municipality","location","day","ismajor","crashdatetime"\n'
)


def row(**changes: str) -> str:
    values = {
        "diedcount": "0",
        "injuredcount": "1",
        "participantcount": "2",
        "crashtype": "сблъскване между МПС отзад",
        "ptp_roadclass": "",
        "region": "СОФИЯ",
        "municipality": "СТОЛИЧНА",
        "latitude": "42.7",
        "longitude": "23.3",
        "ismajor": "0",
        "crashdatetime": "2026-03-01 10:00:00",
    }
    values.update(changes)
    return (
        f'"{values["diedcount"]}","{values["injuredcount"]}","{values["participantcount"]}",'
        f'"{values["crashtype"]}","в населено място","","{values["ptp_roadclass"]}","2026",'
        f'"{values["region"]}","10","1","3","{values["latitude"]}","{values["longitude"]}",'
        f'"{values["municipality"]}","","1","{values["ismajor"]}","{values["crashdatetime"]}"\n'
    )


def parse(*rows: str, header: str = HEADER):
    return parse_crashes((header + "".join(rows)).encode("utf-8-sig"), now=NOW)


def test_real_file_sample_is_parsed_and_every_skip_is_counted() -> None:
    result = parse_crashes(FIXTURE.read_bytes(), now=NOW)
    summary = result.summary
    assert (summary.rows, summary.accepted, summary.skipped) == (10, 7, 3)
    assert summary.missing_coordinates == 1
    assert summary.outside_bulgaria == 1
    assert summary.duplicates == 1
    assert summary.invalid == 0 and summary.future == 0
    fatal = next(item for item in result.records if item.fatalities)
    assert (fatal.fatalities, fatal.injuries, fatal.participants) == (2, 1, 4)
    assert fatal.region == "ПЛОВДИВ" and fatal.is_major is True
    assert fatal.latitude == pytest.approx(42.2141565)
    assert fatal.longitude == pytest.approx(24.99354146)
    classes = {item.road_class for item in result.records}
    assert classes == {None, "автомагистрала"}


def test_local_time_becomes_utc_across_the_daylight_saving_change() -> None:
    result = parse(
        row(crashdatetime="2025-07-28 16:20:00"),
        row(crashdatetime="2025-12-20 13:10:00", latitude="42.71"),
    )
    summer, winter = (item.occurred_at for item in result.records)
    assert summer == datetime(2025, 7, 28, 13, 20, tzinfo=UTC)
    assert winter == datetime(2025, 12, 20, 11, 10, tzinfo=UTC)


def test_identifiers_are_stable_and_identical_rows_are_deduplicated() -> None:
    first = parse(row(), row(latitude="42.71"))
    again = parse(row(), row(latitude="42.71"))
    assert [item.id for item in first.records] == [item.id for item in again.records]
    assert len({item.id for item in first.records}) == 2
    assert all(len(item.id) == 32 for item in first.records)
    duplicated = parse(row(), row(), row())
    assert duplicated.summary.duplicates == 2 and duplicated.summary.accepted == 1


def test_unusable_rows_are_skipped_not_repaired() -> None:
    result = parse(
        row(),
        row(latitude="", longitude=""),
        row(latitude="abc"),
        row(latitude="nan"),
        row(diedcount="-1"),
        row(injuredcount="x"),
        row(ismajor="2"),
        row(crashdatetime="29.11.2026 10:00"),
        row(latitude="30.9", longitude="22.2"),
        row(latitude="23.3", longitude="42.7"),
        row(crashdatetime="2027-06-01 10:00:00"),
    )
    summary = result.summary
    assert summary.accepted == 1
    assert summary.missing_coordinates == 1
    assert summary.invalid == 6
    assert summary.outside_bulgaria == 2
    assert summary.future == 1
    assert summary.rows == 11


def test_a_crash_one_day_ahead_is_tolerated_for_clock_skew() -> None:
    assert parse(row(crashdatetime="2026-11-30 11:00:00")).summary.accepted == 1
    assert parse(row(crashdatetime="2026-12-02 11:00:00"), row()).summary.future == 1


def test_changed_or_damaged_files_are_rejected() -> None:
    with pytest.raises(ProviderResponseInvalid, match="columns changed"):
        parse("1,2\n", header='"a","b"\n')
    with pytest.raises(ProviderResponseInvalid, match="UTF-8"):
        parse_crashes(b"\xff\xfe\x00bad", now=NOW)
    with pytest.raises(ProviderResponseInvalid, match="no usable records"):
        parse(row(latitude=""))
    with pytest.raises(ProviderResponseInvalid, match="columns changed"):
        parse_crashes(b"", now=NOW)


def test_row_limit_protects_memory(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(parser_module, "MAX_ROWS", 2)
    with pytest.raises(ProviderResponseInvalid, match="row limit"):
        parse(row(), row(latitude="42.71"), row(latitude="42.72"))


def test_a_naive_clock_is_a_programming_error() -> None:
    with pytest.raises(ValueError, match="offset"):
        parse_crashes(b"", now=datetime(2026, 1, 1))


def listing(*resources: dict[str, object], success: bool = True) -> httpx.Response:
    return httpx.Response(200, json={"success": success, "resources": list(resources)})


def resource(uri: str = RESOURCE, created: str = "2026-11-29 11:05:46", **extra: object):
    return {
        "uri": uri,
        "dataset_uri": DATASET_URI,
        "file_format": "CSV",
        "created_at": created,
        **extra,
    }


def source_with(handler) -> tuple[httpx.AsyncClient, MvrCrashSource]:
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return client, MvrCrashSource(client, clock=lambda: NOW)


def test_download_discovers_the_current_resource_and_returns_the_csv() -> None:
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if request.url.path == "/api/listResources":
            return listing(resource())
        return httpx.Response(
            200, content=FIXTURE.read_bytes(), headers={"Content-Type": "text/csv;charset=UTF-8"}
        )

    async def check() -> None:
        client, source = source_with(handler)
        async with client:
            download = await source.download()
        assert download.resource_uri == RESOURCE and download.retrieved_at == NOW
        assert parse_crashes(download.content, now=NOW).summary.accepted == 7

    asyncio.run(check())
    listing_call, file_call = calls
    assert listing_call.method == "POST"
    assert json.loads(listing_call.content) == {"criteria": {"dataset_uri": DATASET_URI}}
    assert file_call.method == "GET"
    assert file_call.url.path == f"/resource/download/{RESOURCE}/csv"
    assert file_call.headers["Accept-Encoding"] == "identity"


def test_the_newest_csv_wins_and_other_resources_are_ignored() -> None:
    newest = "11111111-1111-4111-8111-111111111111"

    def handler(request: httpx.Request) -> httpx.Response:
        return listing(
            resource(uri=RESOURCE, created="2026-11-29 10:05:46"),
            resource(uri=newest, created="2026-11-29 11:05:46"),
            resource(uri="22222222-2222-4222-8222-222222222222", file_format="XLSX"),
            resource(uri="33333333-3333-4333-8333-333333333333", dataset_uri="other"),
        )

    async def check() -> str:
        client, source = source_with(handler)
        async with client:
            return await source.resource_uri()

    assert asyncio.run(check()) == newest


@pytest.mark.parametrize(
    "response",
    [
        listing(),
        listing(resource(file_format="XLSX")),
        listing(resource(), success=False),
        httpx.Response(200, json={"success": True}),
        httpx.Response(200, json=["not", "an", "object"]),
        httpx.Response(200, content=b"<html>maintenance</html>"),
        listing(resource(uri="../../etc/passwd")),
        listing(resource(created=None, uri=None)),
    ],
)
def test_unusable_listings_are_invalid(response: httpx.Response) -> None:
    async def check() -> None:
        client, source = source_with(lambda request: response)
        async with client:
            with pytest.raises(ProviderResponseInvalid):
                await source.resource_uri()

    asyncio.run(check())


@pytest.mark.parametrize(
    ("download", "failure"),
    [
        (
            httpx.Response(200, content=b"<html></html>", headers={"Content-Type": "text/html"}),
            ProviderResponseInvalid,
        ),
        (
            httpx.Response(302, headers={"Location": "https://data.egov.bg/"}),
            ProviderResponseInvalid,
        ),
        (httpx.Response(404, json={"success": False}), ProviderResponseInvalid),
        (httpx.Response(503, content=b"maintenance"), ProviderUnavailable),
    ],
)
def test_bad_downloads_are_classified(download: httpx.Response, failure: type[Exception]) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return listing(resource()) if request.url.path == "/api/listResources" else download

    async def check() -> None:
        client, source = source_with(handler)
        async with client:
            with pytest.raises(failure):
                await source.download()

    asyncio.run(check())


def test_an_oversized_download_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(adapter, "MAX_DOWNLOAD_BYTES", 100)

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/listResources":
            return listing(resource())
        return httpx.Response(200, content=b"x" * 500, headers={"Content-Type": "text/csv"})

    async def check() -> None:
        client, source = source_with(handler)
        async with client:
            with pytest.raises(ProviderResponseInvalid, match="limit"):
                await source.download()

    asyncio.run(check())
