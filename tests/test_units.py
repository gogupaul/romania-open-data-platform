import json

import pandas as pd
import pytest

from roplatform import quality, sources
from roplatform.config import METRIC_BY_ID, METRICS
from roplatform.lake import period_parts


def jsonstat(values, status=None):
    dims = {"unit": ["PC"], "geo": ["EU27_2020", "RO"], "time": ["2023", "2024", "2025"]}
    return json.dumps({
        "id": list(dims), "size": [len(v) for v in dims.values()], "value": values, "status": status or {},
        "dimension": {d: {"category": {"index": {c: i for i, c in enumerate(v)}}}
                      for d, v in dims.items()},
    })


def test_eurostat_decodes_sparse_row_major_index():
    records = sources.parse_eurostat(jsonstat({"0": 1.5, "5": 9, "4": 7}, {"5": "p"}))
    assert {(r["geo"], r["period"], r["value"], r["flag"]) for r in records} == {
        ("EU27_2020", "2023", 1.5, ""), ("RO", "2024", 7.0, ""), ("RO", "2025", 9.0, "p")}


def test_worldbank_maps_codes_and_drops_nulls():
    rows = [{"countryiso3code": "ROU", "date": "2024", "value": 3.5},
            {"countryiso3code": "EUU", "date": "2025", "value": None}]
    assert sources.parse_worldbank(json.dumps([{"pages": 1}, rows])) == [
        {"geo": "RO", "period": "2024", "value": 3.5, "flag": ""}]


def test_worldbank_error_body_is_not_treated_as_empty_data():
    with pytest.raises(ValueError, match="no data"):
        sources.parse_worldbank(json.dumps([{"message": [{"value": "bad indicator"}]}]))


def test_periods():
    assert period_parts("2025") == (2025, None, "2025-12-31")
    assert period_parts("2025-S1") == (2025, 1, "2025-06-30")


def test_metric_ids_are_unique():
    assert len(METRIC_BY_ID) == len(METRICS)


def checks_for(rows):
    frame = pd.DataFrame(rows, columns=["metric_id", "geo", "period", "year", "value"])
    result = quality.run_checks(frame, [METRIC_BY_ID["unemployment"]], current_year=2026)
    return {c.name: c for c in result}


def test_quality_blocks_missing_geography_duplicates_and_impossible_values():
    row = ("unemployment", "RO", "2025", 2025, 250.0)
    result = checks_for([row, row])
    failed = {c.name for c in quality.blocking(list(result.values()))}
    assert failed == {"both_geographies", "unique_geo_period", "value_in_bounds"}


def test_stale_data_warns_without_blocking():
    result = checks_for([("unemployment", g, "2019", 2019, 5.0) for g in ("RO", "EU27_2020")])
    assert not result["freshness"].passed
    assert quality.blocking(list(result.values())) == []
