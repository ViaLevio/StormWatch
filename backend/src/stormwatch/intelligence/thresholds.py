"""Configurable thresholds for app-generated hazards.

These are StormWatch-defined screening levels, not official warning criteria. Official
warnings always keep the issuing authority's severity.
"""

from dataclasses import dataclass, field
from datetime import timedelta
from typing import Literal

Severity = Literal["MODERATE", "HIGH", "CRITICAL"]


@dataclass(frozen=True)
class Levels:
    """Values at or above `moderate`, `high` and `critical` trigger each severity.

    With `below=True` the comparison is reversed: values strictly below each level trigger it.
    """

    moderate: float
    high: float
    critical: float
    below: bool = False

    def __post_init__(self) -> None:
        ordered = (self.moderate, self.high, self.critical)
        if list(ordered) != sorted(ordered, reverse=self.below) or len(set(ordered)) != 3:
            raise ValueError("Levels must be strictly ordered by severity")

    def reached(self, value: float, level: float) -> bool:
        return value < level if self.below else value >= level

    def severity(self, value: float) -> Severity | None:
        if self.reached(value, self.critical):
            return "CRITICAL"
        if self.reached(value, self.high):
            return "HIGH"
        if self.reached(value, self.moderate):
            return "MODERATE"
        return None


@dataclass(frozen=True)
class HazardThresholds:
    # Hourly precipitation rate in mm/h.
    heavy_rain: Levels = field(default_factory=lambda: Levels(7.6, 16, 50))
    # Mean 10 m wind speed in km/h, near-gale, gale and storm on the Beaufort scale.
    strong_wind: Levels = field(default_factory=lambda: Levels(50, 62, 89))
    # Model visibility in metres; below 1 km matches the WMO fog visibility criterion.
    low_visibility: Levels = field(default_factory=lambda: Levels(1000, 200, 50, below=True))
    # Inputs retrieved longer ago than this are stale.
    forecast_max_age: timedelta = timedelta(hours=6)
    warning_max_age: timedelta = timedelta(minutes=30)


DEFAULT_THRESHOLDS = HazardThresholds()
