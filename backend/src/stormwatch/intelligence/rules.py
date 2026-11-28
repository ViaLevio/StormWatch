"""Pure threshold rules over an hourly forecast series.

Thunderstorm, snow, hail and flood candidates need inputs the shared `Forecast` contract does
not carry yet (weather code, snowfall, gusts). Those hazards come only from official warnings.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

from stormwatch.domain.models import Forecast, HazardType, SourceMetadata
from stormwatch.intelligence.thresholds import HazardThresholds, Levels, Severity

FORECAST_STEP = timedelta(hours=1)
SEVERITY_RANK: dict[Severity, int] = {"MODERATE": 1, "HIGH": 2, "CRITICAL": 3}


class Assessment(StrEnum):
    DETECTED = "DETECTED"
    NOT_DETECTED = "NOT_DETECTED"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class Rule:
    hazard: HazardType
    value: Callable[[Forecast], float | None]
    levels: Callable[[HazardThresholds], Levels]
    unit: str
    summary: str


RULES = (
    Rule(
        HazardType.HEAVY_RAIN,
        lambda forecast: forecast.precipitation_mm_per_hour,
        lambda thresholds: thresholds.heavy_rain,
        "mm/h",
        "Forecast hourly precipitation reaches a StormWatch heavy-rain threshold",
    ),
    Rule(
        HazardType.STRONG_WIND,
        lambda forecast: forecast.wind_speed_km_per_hour,
        lambda thresholds: thresholds.strong_wind,
        "km/h",
        "Forecast mean wind speed reaches a StormWatch strong-wind threshold",
    ),
    Rule(
        HazardType.FOG,
        lambda forecast: forecast.visibility_m,
        lambda thresholds: thresholds.low_visibility,
        "m",
        "Forecast model visibility is low; this is model output, not observed fog",
    ),
)


@dataclass(frozen=True)
class Exceedance:
    hazard: HazardType
    severity: Severity
    starts_at: datetime
    ends_at: datetime
    peak: float
    source: SourceMetadata


@dataclass(frozen=True)
class RuleResult:
    assessment: Assessment
    exceedances: list[Exceedance]


def apply_rule(
    rule: Rule, forecasts: Sequence[Forecast], thresholds: HazardThresholds, complete: bool
) -> RuleResult:
    """Group consecutive hourly exceedances. `forecasts` must be ordered and unique by time.

    Without exceedances, any missing value or missing hour leaves the hazard unknown.
    """
    levels = rule.levels(thresholds)
    exceedances: list[Exceedance] = []
    run: list[tuple[Forecast, float, Severity]] = []
    missing = not complete or not forecasts

    def close() -> None:
        if run:
            values = [value for _, value, _ in run]
            exceedances.append(
                Exceedance(
                    hazard=rule.hazard,
                    severity=max((severity for *_, severity in run), key=SEVERITY_RANK.__getitem__),
                    starts_at=run[0][0].valid_at,
                    ends_at=run[-1][0].valid_at,
                    peak=min(values) if levels.below else max(values),
                    source=run[0][0].source,
                )
            )
            run.clear()

    previous: datetime | None = None
    for forecast in forecasts:
        if previous is not None and forecast.valid_at - previous != FORECAST_STEP:
            close()
        previous = forecast.valid_at
        value = rule.value(forecast)
        if value is None:
            missing = True
            close()
            continue
        severity = levels.severity(value)
        if severity is None:
            close()
        else:
            run.append((forecast, value, severity))
    close()

    if exceedances:
        return RuleResult(Assessment.DETECTED, exceedances)
    return RuleResult(Assessment.UNKNOWN if missing else Assessment.NOT_DETECTED, [])
