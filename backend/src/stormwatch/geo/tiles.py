"""Web Mercator (EPSG:3857) tile arithmetic for MapLibre-compatible raster sources."""

from math import asinh, atan, degrees, pi, radians, sinh, tan

from stormwatch.domain.models import Bounds

EARTH_RADIUS_M = 6378137.0
MAX_LATITUDE = degrees(atan(sinh(pi)))
MercatorBounds = tuple[float, float, float, float]


def to_mercator(longitude: float, latitude: float) -> tuple[float, float]:
    latitude = max(-MAX_LATITUDE, min(MAX_LATITUDE, latitude))
    return EARTH_RADIUS_M * radians(longitude), EARTH_RADIUS_M * asinh(tan(radians(latitude)))


def check_tile(z: int, x: int, y: int) -> None:
    if z < 0 or not (0 <= x < 2**z and 0 <= y < 2**z):
        raise ValueError("Tile coordinates are outside the Web Mercator grid")


def tile_bounds(z: int, x: int, y: int) -> Bounds:
    """WGS84 bounds of an XYZ tile with its origin at the north-west corner."""
    check_tile(z, x, y)
    size = 2**z

    def latitude(row: int) -> float:
        return degrees(atan(sinh(pi * (1 - 2 * row / size))))

    return (x / size * 360 - 180, latitude(y + 1), (x + 1) / size * 360 - 180, latitude(y))


def tile_bounds_mercator(z: int, x: int, y: int) -> MercatorBounds:
    west, south, east, north = tile_bounds(z, x, y)
    min_x, min_y = to_mercator(west, south)
    max_x, max_y = to_mercator(east, north)
    return min_x, min_y, max_x, max_y


def intersection(first: Bounds, second: Bounds) -> Bounds | None:
    west, south = max(first[0], second[0]), max(first[1], second[1])
    east, north = min(first[2], second[2]), min(first[3], second[3])
    if west >= east or south >= north:
        return None
    return west, south, east, north


def check_bounds(bounds: Bounds) -> Bounds:
    west, south, east, north = bounds
    if not (-180 <= west < east <= 180 and -90 <= south < north <= 90):
        raise ValueError("Bounds must be west, south, east, north in WGS84 without crossing 180°")
    return bounds


def mercator_extent(bounds: Bounds) -> Bounds | None:
    return intersection(check_bounds(bounds), (-180, -MAX_LATITUDE, 180, MAX_LATITUDE))
