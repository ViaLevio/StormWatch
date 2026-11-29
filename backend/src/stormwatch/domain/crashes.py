"""Internal crash records. These are storage and analysis types, not public response shapes."""

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class CrashRecord:
    """One recorded road accident. The identifier is a hash of the source row."""

    id: str
    occurred_at: datetime
    longitude: float
    latitude: float
    fatalities: int
    injuries: int
    participants: int
    crash_type: str
    road_class: str | None
    region: str
    municipality: str
    is_major: bool


@dataclass(frozen=True)
class CrashPoint:
    """The fields hotspot analysis needs from a stored accident."""

    longitude: float
    latitude: float
    occurred_at: datetime
    fatalities: int
    injuries: int
