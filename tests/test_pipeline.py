"""End to end on fixtures: Dagster -> lake -> embedded Postgres -> report -> dashboard."""

import json
from pathlib import Path

import dagster as dg
from conftest import FIXTURES, FakeSession
from streamlit.testing.v1 import AppTest

from roplatform import db, sources
from roplatform.config import METRICS
from roplatform.definitions import defs, refresh, weekly
from roplatform.warehouse import query

DASHBOARD = Path(__file__).parents[1] / "src" / "roplatform" / "dashboard.py"


def run_job(raise_on_error=True):
    return defs.get_job_def(refresh.name).execute_in_process(raise_on_error=raise_on_error)


def sql(database, statement):
    with db.connect(database) as conn:
        return query(conn, statement)


def facts():
    return sql("warehouse", "SELECT metric_id, geo, period, value FROM v_observation ORDER BY 1, 2, 3")


def test_full_run_rerun_and_source_withdrawal(platform, monkeypatch):
    assert run_job().success
    first = facts()
    assert set(first["metric_id"]) == {m.id for m in METRICS}
    assert (platform / "report" / "findings.md").read_text().startswith("# Romania vs the EU-27")
    assert not AppTest.from_file(str(DASHBOARD), default_timeout=60).run().exception

    # Same inputs again: nothing duplicates.
    assert run_job().success
    assert facts().equals(first)
    assert list(sql("ops", "SELECT status FROM pipeline_run")["status"]) == ["success", "success"]

    # The source drops an observation: the warehouse must drop it too.
    doc = json.loads((FIXTURES / "unemployment.json").read_text())
    del doc["value"][next(iter(doc["value"]))]
    monkeypatch.setattr(sources, "http_session",
                        lambda: FakeSession({"unemployment": json.dumps(doc)}))
    assert run_job().success
    assert len(facts()) == len(first) - 1


def test_bad_extract_is_recorded_and_never_reaches_the_warehouse(platform, monkeypatch):
    assert run_job().success
    before = facts()

    doc = json.loads((FIXTURES / "unemployment.json").read_text())
    doc["value"] = {key: 999 for key in doc["value"]}
    monkeypatch.setattr(sources, "http_session",
                        lambda: FakeSession({"unemployment": json.dumps(doc)}))
    assert not run_job(raise_on_error=False).success

    assert facts().equals(before)
    runs = sql("ops", "SELECT status FROM pipeline_run ORDER BY started_at")
    assert list(runs["status"]) == ["success", "failed"]
    failed = sql("ops", "SELECT metric_id, check_name FROM quality_result WHERE NOT passed "
                        "AND severity = 'error'")
    assert failed.values.tolist() == [["unemployment", "value_in_bounds"]]


def test_schedule_is_weekly_and_on_by_default():
    assert weekly.cron_schedule == "0 6 * * 1"
    assert weekly.default_status == dg.DefaultScheduleStatus.RUNNING
