import pytest

from stormwatch.domain.models import MultiPolygon, Point, Polygon
from stormwatch.geo.distance import EARTH_RADIUS_KM, distance_km, segment_distance_km
from stormwatch.geo.intersections import contains, geometry_distance_km, within_radius
from stormwatch.geo.tiles import (
    MAX_LATITUDE,
    check_bounds,
    mercator_extent,
    tile_bounds,
    tile_bounds_mercator,
)

SOFIA = (23.3219, 42.6977)
VARNA = (27.9147, 43.2141)
SQUARE = [[(23.0, 42.0), (24.0, 42.0), (24.0, 43.0), (23.0, 43.0), (23.0, 42.0)]]
HOLE = [(23.4, 42.4), (23.6, 42.4), (23.6, 42.6), (23.4, 42.6), (23.4, 42.4)]


def polygon(*rings) -> Polygon:
    return Polygon(type="Polygon", coordinates=[list(ring) for ring in rings])


def test_distance_is_in_kilometres_not_degrees() -> None:
    assert distance_km(SOFIA, VARNA) == pytest.approx(379, abs=3)
    # One degree of longitude shrinks with latitude; a degree-based distance would not.
    assert distance_km((0, 0), (1, 0)) == pytest.approx(111.2, abs=0.1)
    assert distance_km((0, 60), (1, 60)) == pytest.approx(55.6, abs=0.1)
    assert distance_km(SOFIA, SOFIA) == 0


def test_segment_distance_uses_perpendicular_or_nearest_vertex() -> None:
    one_degree = EARTH_RADIUS_KM * 3.141592653589793 / 180
    assert segment_distance_km((0.5, 1), (0, 0), (1, 0)) == pytest.approx(one_degree, rel=1e-4)
    assert segment_distance_km((2, 0), (0, 0), (1, 0)) == pytest.approx(one_degree, rel=1e-4)
    assert segment_distance_km((5, 5), (1, 1), (1, 1)) == pytest.approx(distance_km((5, 5), (1, 1)))


def test_polygon_inclusion_and_edges_count_as_inside() -> None:
    square = polygon(*SQUARE)
    assert contains(square, SOFIA)
    assert contains(square, (23.5, 42.0))
    assert contains(square, (24.0, 43.0))
    assert not contains(square, (24.0000001, 42.5))
    assert geometry_distance_km(square, (23.5, 42.0)) == 0


def test_holes_are_excluded_but_their_edges_are_not() -> None:
    donut = polygon(SQUARE[0], HOLE)
    assert not contains(donut, (23.5, 42.5))
    assert contains(donut, (23.4, 42.5))
    inside_hole = geometry_distance_km(donut, (23.5, 42.5))
    assert inside_hole == pytest.approx(distance_km((23.5, 42.5), (23.4, 42.5)), rel=1e-3)
    assert within_radius(donut, (23.5, 42.5), inside_hole + 0.001)
    assert not within_radius(donut, (23.5, 42.5), inside_hole - 0.001)


def test_multipolygon_uses_nearest_part() -> None:
    far = [[(27.0, 43.0), (28.0, 43.0), (28.0, 44.0), (27.0, 44.0), (27.0, 43.0)]]
    shape = MultiPolygon(type="MultiPolygon", coordinates=[SQUARE, far])
    assert contains(shape, (27.5, 43.5))
    assert contains(shape, SOFIA)
    assert not contains(shape, (25.5, 43.0))
    assert geometry_distance_km(shape, (26.9, 43.5)) == pytest.approx(
        distance_km((26.9, 43.5), (27.0, 43.5)), rel=1e-3
    )


def test_radius_boundary_is_inclusive() -> None:
    target = Point(type="Point", coordinates=VARNA)
    exact = distance_km(SOFIA, VARNA)
    assert within_radius(target, SOFIA, exact)
    assert within_radius(target, SOFIA, exact + 0.001)
    assert not within_radius(target, SOFIA, exact - 0.001)
    with pytest.raises(ValueError):
        within_radius(target, SOFIA, -1)


def test_invalid_geometry_is_evaluated_without_failing() -> None:
    bowtie = polygon([(23.0, 42.0), (24.0, 43.0), (24.0, 42.0), (23.0, 43.0), (23.0, 42.0)])
    assert contains(bowtie, (23.5, 42.5))
    assert contains(bowtie, (23.9, 42.5))
    assert not contains(bowtie, (23.5, 42.1))
    flat = polygon([(23.0, 42.0), (24.0, 42.0), (23.5, 42.0), (23.0, 42.0)])
    assert contains(flat, (23.5, 42.0))
    # The great-circle edge bulges poleward of the 42° parallel by about 0.12 km mid-edge.
    assert geometry_distance_km(flat, (23.5, 42.1)) == pytest.approx(
        distance_km((23.5, 42.1), (23.5, 42.0)), abs=0.2
    )


def test_web_mercator_tile_bounds() -> None:
    assert tile_bounds(0, 0, 0) == pytest.approx((-180, -MAX_LATITUDE, 180, MAX_LATITUDE))
    half = 20037508.342789244
    assert tile_bounds_mercator(1, 0, 0) == pytest.approx((-half, 0, 0, half), abs=1e-6)
    west, south, east, north = tile_bounds(7, 72, 47)
    assert west <= SOFIA[0] <= east and south <= SOFIA[1] <= north
    for bad in ((0, 1, 0), (2, 0, 4), (-1, 0, 0)):
        with pytest.raises(ValueError):
            tile_bounds(*bad)


def test_bounds_are_checked_and_clipped() -> None:
    assert mercator_extent((-10.0, 80.0, 10.0, 89.0)) == pytest.approx((-10, 80, 10, MAX_LATITUDE))
    assert mercator_extent((-10.0, 86.0, 10.0, 89.0)) is None
    for bad in ((29.0, 41.0, 22.0, 45.0), (22.0, 45.0, 29.0, 41.0), (-181.0, 0.0, 0.0, 1.0)):
        with pytest.raises(ValueError):
            check_bounds(bad)
