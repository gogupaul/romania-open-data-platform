"""Record runs, steps and quality results in the operational database."""

from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime

from . import db
from .quality import Check


@dataclass
class Step:
    row_count: int | None = None


@contextmanager
def step(run_id: str, name: str, final: bool = False):
    """Time a pipeline step. A failure marks the run failed; the final step marks it successful."""
    started, record, error = datetime.now(UTC), Step(), None
    with db.connect("ops") as conn:
        conn.execute("INSERT INTO pipeline_run (run_id) VALUES (%s) ON CONFLICT DO NOTHING", [run_id])
    try:
        yield record
    except BaseException as exc:
        error = f"{type(exc).__name__}: {exc}"[:2000]
        raise
    finally:
        status = "failed" if error else "success"
        with db.connect("ops") as conn:
            conn.execute(
                "INSERT INTO step_run VALUES (%s, %s, %s, %s, %s, %s, %s) "
                "ON CONFLICT (run_id, step) DO UPDATE SET status = EXCLUDED.status, "
                "row_count = EXCLUDED.row_count, error = EXCLUDED.error, "
                "started_at = EXCLUDED.started_at, finished_at = EXCLUDED.finished_at",
                [run_id, name, status, record.row_count, error, started, datetime.now(UTC)])
            if error or final:
                conn.execute(
                    "UPDATE pipeline_run SET status = %s, finished_at = now() WHERE run_id = %s",
                    [status, run_id])


def save_checks(run_id: str, checks: list[Check]) -> None:
    with db.connect("ops") as conn, conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO quality_result VALUES (%s, %s, %s, %s, %s, %s) "
            "ON CONFLICT (run_id, metric_id, check_name) DO UPDATE SET passed = EXCLUDED.passed, "
            "detail = EXCLUDED.detail, severity = EXCLUDED.severity",
            [(run_id, c.metric_id, c.name, c.severity, c.passed, c.detail) for c in checks])
