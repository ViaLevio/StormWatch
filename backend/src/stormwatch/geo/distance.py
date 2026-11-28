"""Great-circle distances in kilometres on a spherical Earth.

The IUGG mean radius keeps errors within about 0.5 % of ellipsoidal distances, which is
adequate for hazard proximity. Never compare raw degree differences as distances.
"""

from math import asin, atan2, cos, radians, sin, sqrt

from stormwatch.domain.models import Position

EARTH_RADIUS_KM = 6371.0088
Vector = tuple[float, float, float]


def unit_vector(position: Position) -> Vector:
    longitude, latitude = radians(position[0]), radians(position[1])
    return cos(latitude) * cos(longitude), cos(latitude) * sin(longitude), sin(latitude)


def dot(a: Vector, b: Vector) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a: Vector, b: Vector) -> Vector:
    return a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]


def norm(a: Vector) -> float:
    return sqrt(dot(a, a))


def angle(a: Vector, b: Vector) -> float:
    return atan2(norm(cross(a, b)), dot(a, b))


def distance_km(first: Position, second: Position) -> float:
    return EARTH_RADIUS_KM * angle(unit_vector(first), unit_vector(second))


def segment_distance_km(point: Position, start: Position, end: Position) -> float:
    """Distance from a point to the great-circle arc between two vertices."""
    p, a, b = unit_vector(point), unit_vector(start), unit_vector(end)
    normal = cross(a, b)
    length = norm(normal)
    if length < 1e-15:
        return EARTH_RADIUS_KM * min(angle(p, a), angle(p, b))
    normal = (normal[0] / length, normal[1] / length, normal[2] / length)
    # The perpendicular foot lies on the arc when it is between both vertices.
    if dot(cross(a, p), normal) >= 0 and dot(cross(p, b), normal) >= 0:
        return EARTH_RADIUS_KM * asin(min(1.0, abs(dot(p, normal))))
    return EARTH_RADIUS_KM * min(angle(p, a), angle(p, b))
