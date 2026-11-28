from datetime import UTC, datetime, timedelta

import pytest

from stormwatch.domain.models import (
    Forecast,
    HazardType,
    OfficialWarning,
    Polygon,
    SourceMetadata,
)
from stormwatch.intelligence.evaluator import (
    ForecastInput,
    HazardQuery,
    WarningInput,
    evaluate,
)
from stormwatch.intelligence.rules import Assessment
from stormwatch.intelligence.thresholds import DEFAULT_THRESHOLDS, HazardThresholds, Levels
from stormwatch.providers.base import TimeWindow

SOFIA = (23.3219, 42.6977)
NOW = datetime(2026, 11, 28, 9, 0, tzinfo=UTC)
WINDOW = TimeWindow(NOW, NOW + timedelta(hours=3))
QUERY = HazardQuery(point=SOFIA, radius_km=25, window=WINDOW, now=NOW)
FORECAST_SOURCE = SourceMetadata(
    provider="Open-Meteo",
    product="Hourly weather forecast",
    retrieved_at=NOW - timedelta(minutes=10),
    attribution="Weather data by Open-Meteo.com",
)
CALM = {"precipitation_mm_per_hour": 0.0, "wind_speed_km_per_hour": 10.0, "visibility_m": 20000.0}
AREA = Polygon(
    type="Polygon",
    coordinates=[[(23.0, 42.5), (23.6, 42.5), (23.6, 42.9), (23.0, 42.9), (23.0, 42.5)]],
)


def hours(*rows: dict, source: SourceMetadata = FORECAST_SOURCE) -> ForecastInput:
    return ForecastInput(
        point=SOFIA,
        forecasts=[
            Forecast(valid_at=NOW + timedelta(hours=index), source=source, **{**CALM, **row})
            for index, row in enumerate(rows)
        ],
    )


def calm(count: int = 4) -> ForecastInput:
    return hours(*[{}] * count)


def warning(**changes) -> OfficialWarning:
    values = {
        "id": "meteoalarm-bg-1",
        "type": HazardType.THUNDERSTORM,
        "status": "ACTIVE",
        "severity": "HIGH",
        "origin": "OFFICIAL",
        "geometry": AREA,
        "issued_at": NOW - timedelta(hours=1),
        "starts_at": NOW - timedelta(minutes=30),
        "ends_at": NOW + timedelta(hours=6),
        "source": SourceMetadata(
            provider="MeteoAlarm",
            product="Official warnings",
            retrieved_at=NOW - timedelta(minutes=5),
            attribution="MeteoAlarm, NIMH Bulgaria",
        ),
        "provider_warning_id": "2.49.0.0.100.0.BG.1",
        "issuer": "NIMH Bulgaria",
        "authority_severity": "Orange",
    }
    return OfficialWarning(**{**values, **changes})


def warnings(
    *items: OfficialWarning, retrieved_at=NOW - timedelta(minutes=5)
) -> list[WarningInput]:
    return [WarningInput(provider="MeteoAlarm", retrieved_at=retrieved_at, warnings=list(items))]


@pytest.mark.parametrize(
    ("field", "below", "above", "hazard"),
    [
        ("precipitation_mm_per_hour", 7.59, 7.6, HazardType.HEAVY_RAIN),
        ("wind_speed_km_per_hour", 49.99, 50.0, HazardType.STRONG_WIND),
        ("visibility_m", 1000.0, 999.9, HazardType.FOG),
    ],
)
def test_thresholds_are_exact_at_the_boundary(field, below, above, hazard) -> None:
    quiet = evaluate(QUERY, hours({field: below}, {}, {}, {}), [])
    assert quiet.assessments[hazard] is Assessment.NOT_DETECTED
    assert not quiet.hazards
    loud = evaluate(QUERY, hours({field: above}, {}, {}, {}), [])
    assert loud.assessments[hazard] is Assessment.DETECTED
    (detected,) = loud.hazards
    assert (detected.type, detected.severity, detected.origin) == (
        hazard,
        "MODERATE",
        "APP_GENERATED",
    )


def test_groups_consecutive_hours_and_reports_peak_severity() -> None:
    result = evaluate(
        QUERY,
        hours(
            {"precipitation_mm_per_hour": 8.0},
            {"precipitation_mm_per_hour": 20.0},
            {},
            {"precipitation_mm_per_hour": 55.0},
        ),
        [],
    )
    first, second = result.hazards
    assert (first.starts_at, first.ends_at, first.severity) == (
        NOW,
        NOW + timedelta(hours=1),
        "HIGH",
    )
    assert "Peak 20 mm/h" in (first.description or "")
    assert (second.starts_at, second.severity) == (NOW + timedelta(hours=3), "CRITICAL")
    assert first.status == "FORECAST" and first.source == FORECAST_SOURCE
    assert first.issued_at == FORECAST_SOURCE.retrieved_at


def test_fog_is_labelled_as_model_visibility() -> None:
    (fog,) = evaluate(QUERY, hours({"visibility_m": 150.0}, {}, {}, {}), []).hazards
    assert fog.type is HazardType.FOG and fog.severity == "HIGH"
    assert fog.visibility_m == 150.0
    assert "model output, not observed fog" in (fog.description or "")


def test_never_fabricates_arrival_or_confidence() -> None:
    result = evaluate(
        QUERY, hours({"wind_speed_km_per_hour": 95.0}, {}, {}, {}), warnings(warning())
    )
    assert len(result.hazards) == 2
    assert all(h.estimated_arrival is None and h.confidence is None for h in result.hazards)


def test_is_deterministic() -> None:
    forecast = hours({"precipitation_mm_per_hour": 9.0}, {"wind_speed_km_per_hour": 70.0}, {}, {})
    first = evaluate(QUERY, forecast, warnings(warning()))
    second = evaluate(QUERY, forecast, warnings(warning()))
    assert first == second
    assert [h.id for h in first.hazards] == [h.id for h in second.hazards]


def test_missing_sources_are_unknown_not_safe() -> None:
    result = evaluate(QUERY, None, [], unavailable_sources=["Open-Meteo", "MeteoAlarm"])
    assert set(result.assessments.values()) == {Assessment.UNKNOWN}
    assert result.official_warnings is Assessment.UNKNOWN
    assert result.partial and result.hazards == []
    assert result.unavailable_sources == ["MeteoAlarm", "Open-Meteo"]


def test_null_values_and_missing_hours_are_unknown() -> None:
    nulls = evaluate(QUERY, hours({"visibility_m": None}, {}, {}, {}), [])
    assert nulls.assessments[HazardType.FOG] is Assessment.UNKNOWN
    assert nulls.assessments[HazardType.HEAVY_RAIN] is Assessment.NOT_DETECTED
    short = evaluate(QUERY, calm(2), [])
    assert set(short.assessments.values()) == {Assessment.UNKNOWN}
    gap = calm(4)
    gapped = ForecastInput(SOFIA, [gap.forecasts[0], *gap.forecasts[2:]])
    assert set(evaluate(QUERY, gapped, []).assessments.values()) == {Assessment.UNKNOWN}


def test_stale_forecast_cannot_clear_hazards() -> None:
    old = FORECAST_SOURCE.model_copy(update={"retrieved_at": NOW - timedelta(hours=7)})
    stale = evaluate(QUERY, hours({"precipitation_mm_per_hour": 30.0}, {}, {}, {}, source=old), [])
    assert stale.stale
    assert stale.assessments[HazardType.HEAVY_RAIN] is Assessment.DETECTED
    assert stale.assessments[HazardType.STRONG_WIND] is Assessment.UNKNOWN


def test_forecast_location_outside_radius_is_unknown() -> None:
    far = ForecastInput(point=(27.9147, 43.2141), forecasts=calm(4).forecasts)
    result = evaluate(QUERY, far, [])
    assert set(result.assessments.values()) == {Assessment.UNKNOWN}


def test_official_severity_is_preserved_and_not_conflated() -> None:
    official = warning(severity="MODERATE", authority_severity="Yellow")
    result = evaluate(
        QUERY, hours({"wind_speed_km_per_hour": 95.0}, {}, {}, {}), warnings(official)
    )
    by_origin = {hazard.origin: hazard for hazard in result.hazards}
    kept = by_origin["OFFICIAL"]
    assert isinstance(kept, OfficialWarning)
    assert (kept.severity, kept.authority_severity) == ("MODERATE", "Yellow")
    assert (kept.issuer, kept.provider_warning_id) == ("NIMH Bulgaria", "2.49.0.0.100.0.BG.1")
    assert kept.geometry == AREA and kept.distance_km == 0
    assert by_origin["APP_GENERATED"].severity == "CRITICAL"
    assert result.official_warnings is Assessment.DETECTED


def test_warning_radius_and_polygon_boundary() -> None:
    on_edge = HazardQuery(point=(23.6, 42.7), radius_km=0, window=WINDOW, now=NOW)
    assert evaluate(on_edge, calm(), warnings(warning())).official_warnings is Assessment.DETECTED
    outside = (23.7, 42.7)
    gap_km = (
        evaluate(
            HazardQuery(point=outside, radius_km=50, window=WINDOW, now=NOW),
            calm(),
            warnings(warning()),
        )
        .hazards[0]
        .distance_km
    )
    assert gap_km == pytest.approx(8.2, abs=0.1)
    near = HazardQuery(point=outside, radius_km=8.0, window=WINDOW, now=NOW)
    assert evaluate(near, calm(), warnings(warning())).official_warnings is Assessment.NOT_DETECTED


def test_latest_update_wins_and_cancellation_retracts() -> None:
    original = warning()
    update = warning(
        issued_at=NOW - timedelta(minutes=10), severity="CRITICAL", authority_severity="Red"
    )
    (current,) = evaluate(QUERY, calm(), warnings(update, original)).hazards
    assert current.severity == "CRITICAL"
    cancelled = warning(issued_at=NOW - timedelta(minutes=5), status="CANCELLED")
    result = evaluate(QUERY, calm(), warnings(original, update, cancelled))
    assert result.hazards == []
    assert result.official_warnings is Assessment.NOT_DETECTED


@pytest.mark.parametrize(
    "changes",
    [
        {"ends_at": NOW},
        {"ends_at": NOW - timedelta(minutes=1), "starts_at": NOW - timedelta(hours=2)},
        {"status": "EXPIRED"},
        {"starts_at": NOW + timedelta(hours=4), "status": "FORECAST"},
    ],
)
def test_expired_or_out_of_window_warnings_do_not_match(changes) -> None:
    result = evaluate(QUERY, calm(), warnings(warning(**changes)))
    assert result.hazards == []


def test_empty_warning_feed_is_clear_but_stale_feed_is_unknown() -> None:
    assert evaluate(QUERY, calm(), warnings()).official_warnings is Assessment.NOT_DETECTED
    stale = evaluate(QUERY, calm(), warnings(retrieved_at=NOW - timedelta(hours=1)))
    assert stale.official_warnings is Assessment.UNKNOWN and stale.stale and stale.partial


def test_overlapping_providers_are_kept_separately() -> None:
    other = warning(source=warning().source.model_copy(update={"provider": "NIMH"}), id="nimh-bg-1")
    inputs = [
        *warnings(warning()),
        WarningInput(provider="NIMH", retrieved_at=NOW - timedelta(minutes=5), warnings=[other]),
    ]
    result = evaluate(QUERY, calm(), inputs)
    assert sorted(hazard.id for hazard in result.hazards) == ["meteoalarm-bg-1", "nimh-bg-1"]


def test_thresholds_are_configurable_and_validated() -> None:
    strict = HazardThresholds(heavy_rain=Levels(2, 4, 8))
    result = evaluate(
        QUERY, hours({"precipitation_mm_per_hour": 3.0}, {}, {}, {}), [], thresholds=strict
    )
    assert result.hazards[0].type is HazardType.HEAVY_RAIN
    assert DEFAULT_THRESHOLDS.heavy_rain.moderate == 7.6
    for bad in ((5, 5, 8), (8, 4, 2)):
        with pytest.raises(ValueError):
            Levels(*bad)
    with pytest.raises(ValueError):
        Levels(50, 200, 1000, below=True)


@pytest.mark.parametrize(
    "query",
    [
        lambda: HazardQuery(point=SOFIA, radius_km=-1, window=WINDOW, now=NOW),
        lambda: HazardQuery(point=(190, 0), radius_km=1, window=WINDOW, now=NOW),
        lambda: HazardQuery(point=SOFIA, radius_km=1, window=WINDOW, now=NOW.replace(tzinfo=None)),
        lambda: HazardQuery(
            point=SOFIA, radius_km=1, window=TimeWindow(NOW, NOW - timedelta(hours=1)), now=NOW
        ),
    ],
)
def test_rejects_invalid_queries(query) -> None:
    with pytest.raises(ValueError):
        query()
