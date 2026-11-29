from datetime import UTC, datetime, timedelta

import pytest

from stormwatch.domain.crashes import CrashPoint
from stormwatch.geo.distance import distance_km
from stormwatch.intelligence.crash_hotspots import (
    DEFAULT_POLICY,
    METERS_PER_DEGREE_LATITUDE,
    METERS_PER_DEGREE_LONGITUDE,
    HotspotPolicy,
    find_hotspots,
)

BASE = datetime(2026, 1, 1, tzinfo=UTC)
CELL = DEFAULT_POLICY.cell_meters


def cell_centre(column: int, row: int) -> tuple[float, float]:
    """Longitude and latitude at the middle of a grid cell, away from every edge."""
    return (
        (column + 0.5) * CELL / METERS_PER_DEGREE_LONGITUDE,
        (row + 0.5) * CELL / METERS_PER_DEGREE_LATITUDE,
    )


# The grid cell that contains (23.3, 42.7) in Sofia.
SOFIA_CELL = (int(23.3 * METERS_PER_DEGREE_LONGITUDE // CELL), int(42.7 * 111_132 // CELL))


def crash(
    longitude: float,
    latitude: float,
    *,
    days: int = 0,
    fatalities: int = 0,
    injuries: int = 0,
) -> CrashPoint:
    return CrashPoint(longitude, latitude, BASE + timedelta(days=days), fatalities, injuries)


def cluster(column: int, row: int, count: int, **severity: int) -> list[CrashPoint]:
    longitude, latitude = cell_centre(column, row)
    return [
        crash(longitude + index * 1e-5, latitude + index * 1e-5, days=index, **severity)
        for index in range(count)
    ]


def test_a_cell_needs_the_minimum_number_of_accidents() -> None:
    assert find_hotspots(cluster(*SOFIA_CELL, DEFAULT_POLICY.minimum_accidents - 1)) == []
    (spot,) = find_hotspots(cluster(*SOFIA_CELL, DEFAULT_POLICY.minimum_accidents))
    assert spot.accidents == DEFAULT_POLICY.minimum_accidents


def test_hotspot_sums_severity_takes_the_centroid_and_the_latest_date() -> None:
    members = [
        crash(23.3000, 42.7000, days=1, fatalities=1, injuries=2),
        crash(23.3002, 42.7002, days=9, injuries=1),
        crash(23.3004, 42.7001, days=3),
    ]
    (spot,) = find_hotspots(members, HotspotPolicy(minimum_accidents=3, cell_meters=5_000))
    assert (spot.accidents, spot.fatalities, spot.injuries) == (3, 1, 3)
    assert spot.latest_at == BASE + timedelta(days=9)
    assert spot.longitude == pytest.approx(23.3002)
    assert spot.latitude == pytest.approx(42.7001)


def test_hotspots_are_listed_worst_first_by_fatalities_then_injuries_then_count() -> None:
    column, row = SOFIA_CELL
    points = (
        cluster(column, row, 9)
        + cluster(column + 2, row, 5, injuries=1)
        + cluster(column + 4, row, 5, injuries=2)
        + cluster(column + 6, row, 5, fatalities=1)
    )
    order = [(item.fatalities, item.injuries, item.accidents) for item in find_hotspots(points)]
    assert order == [(5, 0, 5), (0, 10, 5), (0, 5, 5), (0, 0, 9)]


def test_only_the_worst_hotspots_are_returned() -> None:
    column, row = SOFIA_CELL
    points = [
        point
        for offset in range(30)
        for point in cluster(column + offset * 2, row, 5, injuries=offset)
    ]
    spots = find_hotspots(points, HotspotPolicy(maximum_hotspots=4))
    assert [item.injuries for item in spots] == [29 * 5, 28 * 5, 27 * 5, 26 * 5]


def test_ties_are_ordered_deterministically_whatever_the_input_order() -> None:
    column, row = SOFIA_CELL
    points = cluster(column, row, 5) + cluster(column + 2, row, 5) + cluster(column, row + 2, 5)
    forward = find_hotspots(points)
    assert find_hotspots(list(reversed(points))) == forward
    assert [item.latitude for item in forward] == sorted(item.latitude for item in forward)


def test_a_cluster_that_straddles_a_cell_edge_can_fall_under_the_minimum() -> None:
    # Documented limitation: cells are fixed, so a split cluster is counted in two halves.
    column, row = SOFIA_CELL
    edge = (column + 1) * CELL / METERS_PER_DEGREE_LONGITUDE
    _, latitude = cell_centre(column, row)
    points = [crash(edge - 2e-5 * (index + 1), latitude) for index in range(3)] + [
        crash(edge + 2e-5 * (index + 1), latitude) for index in range(3)
    ]
    assert find_hotspots(points) == []
    assert len(find_hotspots(points, HotspotPolicy(minimum_accidents=3))) == 2


def test_the_cell_is_close_to_the_configured_size_across_bulgaria() -> None:
    for latitude in (41.3, 42.7, 44.2):
        width = distance_km(
            (23.0, latitude), (23.0 + 1 / METERS_PER_DEGREE_LONGITUDE * CELL, latitude)
        )
        height = distance_km(
            (23.0, latitude), (23.0, latitude + 1 / METERS_PER_DEGREE_LATITUDE * CELL)
        )
        assert width * 1000 == pytest.approx(CELL, rel=0.03)
        assert height * 1000 == pytest.approx(CELL, rel=0.01)


def test_nothing_in_nothing_out() -> None:
    assert find_hotspots([]) == []


@pytest.mark.parametrize(
    "policy",
    [
        HotspotPolicy(cell_meters=0),
        HotspotPolicy(minimum_accidents=0),
        HotspotPolicy(maximum_hotspots=0),
    ],
)
def test_nonsense_policies_are_rejected(policy: HotspotPolicy) -> None:
    with pytest.raises(ValueError, match="positive"):
        find_hotspots([], policy)
