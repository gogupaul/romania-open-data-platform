"""Data quality checks on the curated layer. Failed 'error' checks block the warehouse load."""

from dataclasses import dataclass

import pandas as pd

from .config import GEOS, Metric

MAX_AGE_YEARS = 3


@dataclass(frozen=True)
class Check:
    metric_id: str
    name: str
    severity: str  # "error" or "warn"
    passed: bool
    detail: str


def run_checks(frame: pd.DataFrame, metrics: list[Metric], current_year: int) -> list[Check]:
    checks = []
    for m in metrics:
        rows = frame[frame["metric_id"] == m.id]

        def check(name, passed, detail="", severity="error", metric_id=m.id):
            checks.append(Check(metric_id, name, severity, bool(passed), "" if passed else detail))

        missing = set(GEOS) - set(rows["geo"])
        check("both_geographies", not missing, f"no rows for {sorted(missing)}")
        duplicates = int(rows.duplicated(["geo", "period"]).sum())
        check("unique_geo_period", duplicates == 0, f"{duplicates} duplicate rows")
        low, high = m.bounds
        outside = rows[~rows["value"].between(low, high)]
        check("value_in_bounds", outside.empty, f"{len(outside)} values outside [{low}, {high}]")
        latest = rows.groupby("geo")["year"].max()
        stale = latest[latest < current_year - MAX_AGE_YEARS]
        check("freshness", stale.empty, f"latest year {stale.to_dict()}", severity="warn")
    return checks


def blocking(checks: list[Check]) -> list[Check]:
    return [c for c in checks if c.severity == "error" and not c.passed]
