"""Group historical accidents into hotspots. This is context, never an alert.

A hotspot is a square grid cell that holds at least `minimum_accidents` accidents inside the
analysis window. The counts are accident concentrations, not risk rates: the source has no
traffic volumes. Cells are fixed, so a cluster that straddles a cell edge can be split into two
smaller cells and fall under the minimum.
"""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from math import cos, floor, radians

from stormwatch.domain.crashes import CrashPoint

# One reference latitude keeps the grid stable across a trip. Bulgaria spans 41.2 to 44.2 degrees
# north, so a cell is at most about 2% off its nominal width.
REFERENCE_LATITUDE = 42.7
METERS_PER_DEGREE_LATITUDE = 111_132.0
METERS_PER_DEGREE_LONGITUDE = 111_320.0 * cos(radians(REFERENCE_LATITUDE))


@dataclass(frozen=True)
class HotspotPolicy:
    window_days: int = 730
    corridor_meters: int = 250
    cell_meters: int = 500
    # Three per cell flagged 200 to 390 cells on a 150 to 500 km route. Five flags 120 to 190.
    minimum_accidents: int = 5
    maximum_hotspots: int = 20


DEFAULT_POLICY = HotspotPolicy()


@dataclass(frozen=True)
class Hotspot:
    longitude: float
    latitude: float
    accidents: int
    fatalities: int
    injuries: int
    latest_at: datetime


def find_hotspots(
    points: Iterable[CrashPoint], policy: HotspotPolicy = DEFAULT_POLICY
) -> list[Hotspot]:
    """Return the most severe hotspots first: fatalities, then injuries, then accident count."""
    if policy.cell_meters <= 0 or policy.minimum_accidents < 1 or policy.maximum_hotspots < 1:
        raise ValueError("Hotspot policy values must be positive")
    cells: dict[tuple[int, int], list[CrashPoint]] = defaultdict(list)
    for point in points:
        column = floor(point.longitude * METERS_PER_DEGREE_LONGITUDE / policy.cell_meters)
        row = floor(point.latitude * METERS_PER_DEGREE_LATITUDE / policy.cell_meters)
        cells[(column, row)].append(point)
    hotspots = [
        Hotspot(
            longitude=sum(item.longitude for item in members) / len(members),
            latitude=sum(item.latitude for item in members) / len(members),
            accidents=len(members),
            fatalities=sum(item.fatalities for item in members),
            injuries=sum(item.injuries for item in members),
            latest_at=max(item.occurred_at for item in members),
        )
        for members in cells.values()
        if len(members) >= policy.minimum_accidents
    ]
    hotspots.sort(
        key=lambda item: (
            -item.fatalities,
            -item.injuries,
            -item.accidents,
            item.latitude,
            item.longitude,
        )
    )
    return hotspots[: policy.maximum_hotspots]
