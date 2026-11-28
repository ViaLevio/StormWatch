"""Deterministic hazard evaluation for a point and radius.

App-generated hazards and official warnings stay separate: official severity is never changed
and app severity never replaces it. Missing or stale input yields UNKNOWN, never a safe result.
Storm movement and arrival are not estimated, so `estimated_arrival` and `confidence` stay null.
"""

import hashlib
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime

from stormwatch.domain.models import (
    Forecast,
    HazardType,
    OfficialWarning,
    Point,
    Position,
    WeatherHazard,
)
from stormwatch.geo.distance import distance_km
from stormwatch.geo.intersections import geometry_distance_km
from stormwatch.intelligence.rules import (
    FORECAST_STEP,
    RULES,
    Assessment,
    Exceedance,
    Rule,
    apply_rule,
)
from stormwatch.intelligence.thresholds import DEFAULT_THRESHOLDS, HazardThresholds
from stormwatch.normalization.times import utc_window
from stormwatch.providers.base import TimeWindow


@dataclass(frozen=True)
class HazardQuery:
    point: Position
    radius_km: float
    window: TimeWindow
    now: datetime

    def __post_init__(self) -> None:
        Point(type="Point", coordinates=self.point)
        if not self.radius_km >= 0:
            raise ValueError("radius_km must not be negative")
        if self.now.utcoffset() is None:
            raise ValueError("now must include an explicit offset")
        utc_window(self.window)


@dataclass(frozen=True)
class ForecastInput:
    """An hourly forecast series for the location it was requested at."""

    point: Position
    forecasts: Sequence[Forecast]


@dataclass(frozen=True)
class WarningInput:
    """Everything one warning provider returned for the query, possibly nothing."""

    provider: str
    retrieved_at: datetime
    warnings: Sequence[OfficialWarning]


@dataclass(frozen=True)
class Evaluation:
    hazards: list[WeatherHazard]
    assessments: dict[HazardType, Assessment]
    official_warnings: Assessment
    stale: bool
    partial: bool
    unavailable_sources: list[str] = field(default_factory=list)


def evaluate(
    query: HazardQuery,
    forecast: ForecastInput | None,
    warnings: Sequence[WarningInput],
    *,
    thresholds: HazardThresholds = DEFAULT_THRESHOLDS,
    unavailable_sources: Sequence[str] = (),
) -> Evaluation:
    """`forecast=None` or an empty `warnings` sequence means the source was unavailable."""
    now = query.now.astimezone(UTC)
    window = utc_window(query.window)
    app_hazards, assessments, forecast_stale = forecast_hazards(
        query, window, now, forecast, thresholds
    )
    official, official_assessment, warnings_stale = official_hazards(
        query, window, now, warnings, thresholds
    )
    hazards = sorted(
        [*app_hazards, *official],
        key=lambda hazard: (hazard.starts_at, hazard.origin, hazard.type, hazard.id),
    )
    unknown = Assessment.UNKNOWN in {*assessments.values(), official_assessment}
    return Evaluation(
        hazards=hazards,
        assessments=assessments,
        official_warnings=official_assessment,
        stale=forecast_stale or warnings_stale,
        partial=unknown or bool(unavailable_sources),
        unavailable_sources=sorted(set(unavailable_sources)),
    )


def forecast_hazards(
    query: HazardQuery,
    window: TimeWindow,
    now: datetime,
    forecast: ForecastInput | None,
    thresholds: HazardThresholds,
) -> tuple[list[WeatherHazard], dict[HazardType, Assessment], bool]:
    unknown = {rule.hazard: Assessment.UNKNOWN for rule in RULES}
    if forecast is None:
        return [], unknown, False
    away_km = distance_km(query.point, forecast.point)
    if away_km > query.radius_km:
        return [], unknown, False

    latest: dict[datetime, Forecast] = {}
    for item in sorted(forecast.forecasts, key=lambda f: (f.valid_at, f.source.retrieved_at)):
        if window.start <= item.valid_at <= window.end:
            latest[item.valid_at] = item
    series = [latest[at] for at in sorted(latest)]
    stale = any(now - item.source.retrieved_at > thresholds.forecast_max_age for item in series)
    complete = covers_window(series, window)

    hazards: list[WeatherHazard] = []
    assessments: dict[HazardType, Assessment] = {}
    for rule in RULES:
        result = apply_rule(rule, series, thresholds, complete)
        assessment = result.assessment
        if stale and assessment is Assessment.NOT_DETECTED:
            assessment = Assessment.UNKNOWN
        assessments[rule.hazard] = assessment
        hazards.extend(
            app_hazard(rule, exceedance, forecast.point, away_km)
            for exceedance in result.exceedances
        )
    return hazards, assessments, stale


def covers_window(series: Sequence[Forecast], window: TimeWindow) -> bool:
    if not series:
        return False
    first = series[0].valid_at
    last = series[-1].valid_at
    return (
        first - window.start < FORECAST_STEP
        and window.end - last < FORECAST_STEP
        and len(series) == (last - first) // FORECAST_STEP + 1
    )


def app_hazard(
    rule: Rule, exceedance: Exceedance, point: Position, away_km: float
) -> WeatherHazard:
    identity = "|".join(
        (
            rule.hazard,
            f"{point[0]:.5f},{point[1]:.5f}",
            exceedance.starts_at.isoformat(),
            exceedance.source.provider,
        )
    )
    digest = hashlib.sha256(identity.encode()).hexdigest()[:16]
    source = exceedance.source
    return WeatherHazard(
        id=f"app-{rule.hazard.lower()}-{digest}",
        type=rule.hazard,
        status="FORECAST",
        severity=exceedance.severity,
        origin="APP_GENERATED",
        geometry=Point(type="Point", coordinates=point),
        issued_at=source.model_run_at or source.retrieved_at,
        starts_at=exceedance.starts_at,
        ends_at=exceedance.ends_at,
        source=source,
        distance_km=round(away_km, 3),
        description=f"{rule.summary}. Peak {exceedance.peak:g} {rule.unit}.",
        visibility_m=exceedance.peak if rule.hazard is HazardType.FOG else None,
    )


def official_hazards(
    query: HazardQuery,
    window: TimeWindow,
    now: datetime,
    inputs: Sequence[WarningInput],
    thresholds: HazardThresholds,
) -> tuple[list[WeatherHazard], Assessment, bool]:
    if not inputs:
        return [], Assessment.UNKNOWN, False
    stale = any(now - item.retrieved_at > thresholds.warning_max_age for item in inputs)

    # Keep the most recently issued version of each provider warning, then drop retractions.
    current: dict[tuple[str, str], OfficialWarning] = {}
    for item in inputs:
        for warning in item.warnings:
            key = (item.provider, warning.provider_warning_id)
            known = current.get(key)
            if known is None or (warning.issued_at, warning.source.retrieved_at) >= (
                known.issued_at,
                known.source.retrieved_at,
            ):
                current[key] = warning

    matched: list[WeatherHazard] = []
    for warning in current.values():
        if warning.status in {"CANCELLED", "EXPIRED"}:
            continue
        if warning.ends_at is not None and (
            warning.ends_at <= now or warning.ends_at < window.start
        ):
            continue
        if warning.starts_at > window.end:
            continue
        away = geometry_distance_km(warning.geometry, query.point)
        if away <= query.radius_km:
            matched.append(warning.model_copy(update={"distance_km": round(away, 3)}))

    if matched:
        return matched, Assessment.DETECTED, stale
    return [], Assessment.UNKNOWN if stale else Assessment.NOT_DETECTED, stale
