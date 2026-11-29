import json

from stormwatch.providers.sentinel_detail import parse_area_metrics


def test_snow_excludes_clouds_and_reports_the_usable_fraction():
    bands = {
        f"B{index}": {"stats": {"mean": value, "sampleCount": 100, "noDataCount": 20}}
        for index, value in enumerate((0.5, 0.4, 0.1))
    }
    payload = {"status": "OK", "data": [{"outputs": {"areas": {"bands": bands}}}]}
    result = parse_area_metrics(json.dumps(payload).encode())
    assert result.cloud_cover_percent == 50
    assert result.snow_cover_percent == 25
    assert result.usable_coverage_percent == 32
    bands["B1"]["stats"]["mean"] = 0.1
    bands["B2"]["stats"]["mean"] = 0
    assert parse_area_metrics(json.dumps(payload).encode()).snow_cover_percent is None


def test_no_pixels_are_unknown_not_zero_percent_snow():
    result = parse_area_metrics(b'{"status":"OK","data":[]}')
    assert result.snow_cover_percent is None
    assert result.cloud_cover_percent is None
    assert result.usable_coverage_percent == 0
