"""Point and radius matching against shared GeoJSON hazard geometry.

Containment follows RFC 7946 and treats edges as straight lines in longitude and latitude.
Points on a ring edge, including a hole edge, count as inside. Distances to edges use
great-circle arcs, so they are in kilometres; for a 1° east-west edge at mid-latitudes the arc
departs from the straight edge by about 0.1 km. Self-intersecting rings are evaluated with the
even-odd rule instead of failing. Geometry crossing the antimeridian is not supported.
"""

from collections.abc import Iterator, Sequence

from stormwatch.domain.models import MultiPolygon, Point, Polygon, Position
from stormwatch.geo.distance import distance_km, segment_distance_km

Geometry = Point | Polygon | MultiPolygon
EDGE_TOLERANCE_DEGREES = 1e-9


def on_segment(point: Position, start: Position, end: Position) -> bool:
    (x, y), (x1, y1), (x2, y2) = point, start, end
    if abs((x2 - x1) * (y - y1) - (y2 - y1) * (x - x1)) > EDGE_TOLERANCE_DEGREES:
        return False
    return (
        min(x1, x2) - EDGE_TOLERANCE_DEGREES <= x <= max(x1, x2) + EDGE_TOLERANCE_DEGREES
        and min(y1, y2) - EDGE_TOLERANCE_DEGREES <= y <= max(y1, y2) + EDGE_TOLERANCE_DEGREES
    )


def edges(ring: Sequence[Position]) -> Iterator[tuple[Position, Position]]:
    return zip(ring, ring[1:], strict=False)


def ring_position(point: Position, ring: Sequence[Position]) -> int:
    """Return 1 inside, 0 on the boundary and -1 outside."""
    x, y = point
    inside = False
    for start, end in edges(ring):
        if on_segment(point, start, end):
            return 0
        (x1, y1), (x2, y2) = start, end
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            inside = not inside
    return 1 if inside else -1


def polygon_contains(point: Position, rings: Sequence[Sequence[Position]]) -> bool:
    shell, *holes = rings
    if ring_position(point, shell) < 0:
        return False
    return all(ring_position(point, hole) <= 0 for hole in holes)


def polygons(geometry: Geometry) -> list[list[list[Position]]]:
    if isinstance(geometry, Polygon):
        return [geometry.coordinates]
    if isinstance(geometry, MultiPolygon):
        return geometry.coordinates
    return []


def contains(geometry: Geometry, point: Position) -> bool:
    if isinstance(geometry, Point):
        return geometry.coordinates == point
    return any(polygon_contains(point, rings) for rings in polygons(geometry))


def geometry_distance_km(geometry: Geometry, point: Position) -> float:
    """Zero inside or on the boundary, otherwise the distance to the nearest edge."""
    if isinstance(geometry, Point):
        return distance_km(point, geometry.coordinates)
    if contains(geometry, point):
        return 0.0
    return min(
        segment_distance_km(point, start, end)
        for rings in polygons(geometry)
        for ring in rings
        for start, end in edges(ring)
    )


def within_radius(geometry: Geometry, point: Position, radius_km: float) -> bool:
    if radius_km < 0:
        raise ValueError("radius_km must not be negative")
    return geometry_distance_km(geometry, point) <= radius_km
