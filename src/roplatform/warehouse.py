"""Load the curated layer into the star schema."""

import pandas as pd
import psycopg

from .config import GEOS, METRICS

UPSERT_METRIC = """
INSERT INTO dim_metric (metric_id, name, domain, unit, source, source_code, comparable)
VALUES (%s, %s, %s, %s, %s, %s, %s)
ON CONFLICT (metric_id) DO UPDATE SET name = EXCLUDED.name, domain = EXCLUDED.domain,
    unit = EXCLUDED.unit, source = EXCLUDED.source, source_code = EXCLUDED.source_code,
    comparable = EXCLUDED.comparable
"""


def load(conn: psycopg.Connection, frame: pd.DataFrame, run_id: str) -> int:
    """Replace the facts of every metric in `frame` in one transaction.

    Replacing (rather than upserting) also removes observations the source has withdrawn.
    """
    with conn.transaction(), conn.cursor() as cur:
        cur.executemany(UPSERT_METRIC, [
            (m.id, m.name, m.domain, m.unit, m.source, m.code, m.comparable) for m in METRICS])
        cur.executemany(
            "INSERT INTO dim_geo (code, name) VALUES (%s, %s) ON CONFLICT (code) DO NOTHING",
            list(GEOS.items()))
        periods = frame[["period", "year", "half", "period_end"]].drop_duplicates("period")
        cur.executemany(
            "INSERT INTO dim_period (period, year, half, period_end) VALUES (%s, %s, %s, %s) "
            "ON CONFLICT (period) DO NOTHING",
            [(r.period, int(r.year), None if pd.isna(r.half) else int(r.half), r.period_end)
             for r in periods.itertuples()])

        cur.execute(
            "CREATE TEMP TABLE staging (metric_id TEXT, geo TEXT, period TEXT, value FLOAT8, flag TEXT) "
            "ON COMMIT DROP")
        with cur.copy("COPY staging FROM STDIN") as copy:
            for r in frame.itertuples():
                copy.write_row((r.metric_id, r.geo, r.period, float(r.value), r.flag))
        cur.execute(
            "DELETE FROM fact_observation WHERE metric_key IN "
            "(SELECT metric_key FROM dim_metric JOIN staging USING (metric_id))")
        cur.execute(
            "INSERT INTO fact_observation (metric_key, geo_key, period_key, value, flag, run_id) "
            "SELECT m.metric_key, g.geo_key, p.period_key, s.value, s.flag, %s FROM staging s "
            "JOIN dim_metric m USING (metric_id) JOIN dim_geo g ON g.code = s.geo "
            "JOIN dim_period p USING (period)", [run_id])
        loaded = cur.rowcount
        if loaded != len(frame):
            raise RuntimeError(f"loaded {loaded} of {len(frame)} rows")
    return loaded


def query(conn: psycopg.Connection, sql: str, params: list | None = None) -> pd.DataFrame:
    with conn.cursor() as cur:
        cur.execute(sql, params)
        frame = pd.DataFrame(cur.fetchall(), columns=[c.name for c in cur.description])
    conn.commit()  # do not leave a read transaction open
    return frame
