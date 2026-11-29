"""Opt-in provider feasibility probes for a fixed, synthetic Sofia test area."""

import argparse
import json
import math
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
from defusedxml import ElementTree

WMS = "https://view.eumetsat.int/geoserver/wms"
LAYER = "mtg_fd:rgb_geocolour"
BULGARIA = (22, 41, 29, 45)
EDR = "https://api.meteoalarm.org/edr/v1"
ROAD_INCIDENTS = "https://datasheet.api.bg/files"


def json_response(client, url, **kwargs):
    response = client.get(url, **kwargs)
    response.raise_for_status()
    return response.json()


def tile_row(latitude, zoom):
    return math.floor(
        (1 - math.asinh(math.tan(math.radians(latitude))) / math.pi) / 2 * 2**zoom
    )


def satellite(client, output):
    response = client.get(
        WMS, params={"service": "WMS", "version": "1.3.0", "request": "GetCapabilities"}
    )
    response.raise_for_status()
    catalog = ElementTree.fromstring(response.content)
    layer = next(
        node
        for node in catalog.findall(".//{*}Layer")
        if node.findtext("{*}Name") == LAYER
    )
    time = next(
        node
        for node in layer.findall("{*}Dimension")
        if node.get("name", "").lower() == "time"
    )
    default = time.get("default")
    extent = (time.text or "").strip()
    last = extent.rsplit(",", 1)[-1].split("/")
    stamp = (
        default
        if default and default.lower() != "current"
        else last[min(1, len(last) - 1)]
    )
    acquired = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    bounds = layer.find("{*}EX_GeographicBoundingBox")
    if bounds is None:
        raise ValueError("The WMS layer did not advertise geographic coverage")
    bbox = [
        float(bounds.findtext("{*}" + edge, default="nan"))
        for edge in (
            "westBoundLongitude",
            "southBoundLatitude",
            "eastBoundLongitude",
            "northBoundLatitude",
        )
    ]
    west, south, east, north = BULGARIA
    if not (bbox[0] <= west < east <= bbox[2] and bbox[1] <= south < north <= bbox[3]):
        raise ValueError(
            "The advertised layer extent does not cover the Bulgaria test bounds"
        )
    projection = "EPSG:3857"

    def mercator_y(latitude):
        return 6378137 * math.asinh(math.tan(math.radians(latitude)))

    response = client.get(
        WMS,
        params={
            "service": "WMS",
            "version": "1.3.0",
            "request": "GetMap",
            "layers": LAYER,
            "styles": "",
            "time": stamp,
            "crs": projection,
            "bbox": ",".join(
                map(
                    str,
                    (
                        6378137 * math.radians(west),
                        mercator_y(south),
                        6378137 * math.radians(east),
                        mercator_y(north),
                    ),
                )
            ),
            "width": 512,
            "height": 432,
            "format": "image/png",
            "transparent": "true",
        },
    )
    response.raise_for_status()
    if not response.content.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("GetMap did not return PNG imagery")
    retrieved = datetime.now(UTC)
    if output:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(response.content)
    return {
        "layer": LAYER,
        "instrument": "MTG FCI",
        "acquiredAt": acquired.isoformat(),
        "retrievedAt": retrieved.isoformat(),
        "frameAgeMinutes": round((retrieved - acquired).total_seconds() / 60, 1),
        "advertisedBounds": bbox,
        "requestedBoundsWgs84": BULGARIA,
        "mapCrs": projection,
        "contentType": response.headers.get("content-type"),
        "bytes": len(response.content),
        "mapEndpoint": str(response.request.url),
    }


def forecast(client, _output):
    data = json_response(
        client,
        "https://api.open-meteo.com/v1/forecast",
        params={
            "latitude": 42.6977,
            "longitude": 23.3219,
            "hourly": "temperature_2m,precipitation,visibility,weather_code",
            "forecast_days": 1,
            "timezone": "GMT",
        },
    )
    return {"hourCount": len(data["hourly"]["time"]), "units": data["hourly_units"]}


def warnings(client, _output):
    collection = json_response(client, EDR + "/collections/warnings")
    token = os.environ.get("METEOALARM_TOKEN")
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    response = client.get(EDR + "/collections/warnings/locations/BG", headers=headers)
    if response.status_code in (401, 403) and not token:
        return {
            "collection": collection["id"],
            "countryStatus": response.status_code,
            "blocked": "METEOALARM_TOKEN required",
        }
    response.raise_for_status()
    return {
        "collection": collection["id"],
        "countryStatus": response.status_code,
        "features": len(response.json()["features"]),
    }


def radar(client, _output):
    data = json_response(client, "https://api.rainviewer.com/public/weather-maps.json")
    frames = data["radar"]["past"]
    zoom = 7
    x = math.floor((23.3219 + 180) / 360 * 2**zoom)
    y = tile_row(42.6977, zoom)
    url = f"https://tilecache.rainviewer.com{frames[-1]['path']}/256/{zoom}/{x}/{y}/2/1_1.png"
    tile = client.get(url)
    tile.raise_for_status()
    if not tile.content.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("Radar tile did not return PNG imagery")
    return {
        "pastFrames": len(frames),
        "futureFrames": len(data["radar"].get("nowcast", [])),
        "latestAt": datetime.fromtimestamp(frames[-1]["time"], UTC).isoformat(),
        "tileBytes": len(tile.content),
    }


def parse_datex(content):
    """Parse DATEX II XML. The NAP serves UTF-8 bytes that declare UTF-16, so fall back to UTF-8."""
    try:
        return ElementTree.fromstring(content)
    except ElementTree.ParseError:
        return ElementTree.fromstring(content.decode("utf-8"))


def road_incidents(client, _output):
    """Check the Bulgarian National Access Point accident feed without storing it."""
    today = datetime.now(UTC).date()
    for days_back in (0, 1):
        stamp = (today - timedelta(days=days_back)).strftime("%Y%m%d")
        name = f"{stamp}_danger_d01.xml"
        response = client.get(f"{ROAD_INCIDENTS}/{name}")
        if response.status_code == 404:
            continue
        response.raise_for_status()
        root = parse_datex(response.content)
        return {
            "file": name,
            "contentType": response.headers.get("content-type"),
            "bytes": len(response.content),
            "rootElement": root.tag.rsplit("}", 1)[-1],
            "situationRecords": len(root.findall(".//{*}situationRecord")),
        }
    return {"error": "NotFound", "checkedDays": 2}


PROBES = {
    "eumetsat": satellite,
    "open-meteo": forecast,
    "meteoalarm": warnings,
    "radar": radar,
    "road-incidents": road_incidents,
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("provider", choices=[*PROBES, "all"])
    parser.add_argument("--satellite-output", type=Path)
    args = parser.parse_args()
    names = PROBES if args.provider == "all" else [args.provider]
    failed = False
    with httpx.Client(timeout=35, follow_redirects=False) as client:
        for name in names:
            try:
                result = PROBES[name](client, args.satellite_output)
                failed |= "blocked" in result
            except httpx.HTTPStatusError as error:
                failed = True
                result = {"error": "HTTP error", "status": error.response.status_code}
            except (
                httpx.RequestError,
                ValueError,
                LookupError,
                ElementTree.ParseError,
            ) as error:
                failed = True
                result = {"error": type(error).__name__}
            print(json.dumps({"provider": name, **result}), flush=True)
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
