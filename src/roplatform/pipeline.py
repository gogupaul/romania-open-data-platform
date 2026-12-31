"""The four pipeline steps as plain functions, independent of the orchestrator."""

from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from . import db, lake, ops, quality, report, sources, warehouse
from .config import METRICS, get_settings, report_dir


def extract_raw(run_id: str, session=None) -> list[str]:
    settings = get_settings()
    session = session or sources.http_session()
    with ops.step(run_id, "raw") as step:
        paths = []
        for metric in METRICS:
            url, payload = sources.fetch(metric, session)
            paths.append(str(lake.write_raw(settings, run_id, metric, url, payload)))
        step.row_count = len(paths)
    return paths


def build_curated(run_id: str, raw_paths: list[str]) -> str:
    with ops.step(run_id, "curated") as step:
        frame = lake.curate([Path(p) for p in raw_paths])
        checks = quality.run_checks(frame, METRICS, datetime.now(UTC).year)
        ops.save_checks(run_id, checks)
        failed = quality.blocking(checks)
        if failed:
            raise ValueError("quality checks failed: " + "; ".join(
                f"{c.metric_id}.{c.name} ({c.detail})" for c in failed))
        step.row_count = len(frame)
        return str(lake.write_curated(get_settings(), frame))


def load_warehouse(run_id: str, curated_path: str) -> int:
    with ops.step(run_id, "warehouse") as step, db.connect("warehouse") as conn:
        step.row_count = warehouse.load(conn, pd.read_parquet(curated_path), run_id)
    return step.row_count


def build_report(run_id: str) -> str:
    with ops.step(run_id, "report", final=True), db.connect("warehouse") as conn:
        return str(report.build(conn, report_dir()))
