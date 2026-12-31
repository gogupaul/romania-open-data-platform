"""Data lake: append-only raw payloads and a typed curated table, both in Parquet."""

from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from .config import METRIC_BY_ID, Metric, Settings
from .sources import PARSERS

CURATED_COLUMNS = ["metric_id", "geo", "period", "year", "half", "period_end", "value", "flag"]


def write_raw(settings: Settings, run_id: str, metric: Metric, url: str, payload: str) -> Path:
    path = settings.raw / f"source={metric.source}" / f"metric={metric.id}" / f"{run_id}.parquet"
    path.parent.mkdir(parents=True, exist_ok=True)
    row = {"metric_id": metric.id, "url": url, "fetched_at": datetime.now(UTC), "payload": payload}
    pd.DataFrame([row]).to_parquet(path, index=False)
    return path


def period_parts(period: str) -> tuple[int, int | None, str]:
    """'2025' -> annual, '2025-S2' -> half-year. Returns (year, half, period end date)."""
    if "-S" in period:
        year, half = period.split("-S")
        return int(year), int(half), f"{year}-06-30" if half == "1" else f"{year}-12-31"
    return int(period), None, f"{period}-12-31"


def curate(raw_files: list[Path]) -> pd.DataFrame:
    rows = []
    for path in raw_files:
        for raw in pd.read_parquet(path).itertuples():
            parse = PARSERS[METRIC_BY_ID[raw.metric_id].source]
            for record in parse(raw.payload):
                year, half, end = period_parts(record["period"])
                rows.append({**record, "metric_id": raw.metric_id, "year": year, "half": half,
                             "period_end": end})
    frame = pd.DataFrame(rows, columns=CURATED_COLUMNS)
    frame["half"] = frame["half"].astype("Int64")
    frame["period_end"] = pd.to_datetime(frame["period_end"]).dt.date
    return frame.sort_values(["metric_id", "geo", "period"], ignore_index=True)


def write_curated(settings: Settings, frame: pd.DataFrame) -> Path:
    path = settings.curated / "observations.parquet"
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    frame.to_parquet(tmp, index=False)
    tmp.replace(path)  # readers never see a half-written file
    return path
