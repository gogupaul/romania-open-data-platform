"""Streamlit dashboard over the warehouse and the operational database."""

import altair as alt
import streamlit as st

from roplatform import db, report
from roplatform.warehouse import query

st.set_page_config(page_title="Romania vs EU-27", layout="wide")


@st.cache_data(ttl=300)
def read(database: str, sql: str):
    with db.connect(database) as conn:
        return query(conn, sql)


st.title("Romania vs EU-27")
history = read("warehouse", "SELECT * FROM v_observation ORDER BY period_end")
if history.empty:
    st.error("The warehouse is empty. Run the pipeline first.")
    st.stop()

indicators, runs = st.tabs(["Indicators", "Pipeline runs"])

with indicators:
    domain = st.segmented_control("Domain", ["economy", "energy", "transport"], default="economy",
                                  format_func=str.title) or "economy"
    with db.connect("warehouse") as conn:
        latest = report.summary(conn)
    latest = latest[latest["domain"] == domain]
    charts = history[history["domain"] == domain]
    columns = st.columns(2)
    for i, (metric, rows) in enumerate(charts.groupby("metric", sort=True)):
        with columns[i % 2].container(border=True):
            first = rows.iloc[0]
            st.subheader(metric)
            head = latest[latest["metric"] == metric]
            if not head.empty:
                row = head.iloc[0]
                left, right = st.columns(2)
                left.metric(f"Romania, {row['period']}", report.number(row["ro_value"], row["unit"]))
                right.metric(f"EU-27, {row['period']}", report.number(row["eu_value"], row["unit"]))
            if not first["comparable"]:
                rows = rows[rows["geo"] == "RO"]
            st.altair_chart(
                alt.Chart(rows).mark_line(point=True).encode(
                    x=alt.X("plot_date:T", title=None),
                    y=alt.Y("value:Q", title=first["unit"], scale=alt.Scale(zero=False)),
                    color=alt.Color("geo_name:N", title=None, legend=alt.Legend(orient="top"),
                                    scale=alt.Scale(domain=["EU-27", "Romania"],
                                                    range=["#003399", "#c8102e"])),
                    tooltip=["geo_name", "period", "value", "flag"],
                ),
                width="stretch",
            )
    st.caption("Sources: Eurostat and World Bank Open Data.")

with runs:
    st.subheader("Runs")
    st.dataframe(read("ops", """
        SELECT r.run_id, r.status, r.started_at,
               round(extract(epoch FROM r.finished_at - r.started_at)::numeric, 1) AS seconds,
               max(s.row_count) FILTER (WHERE s.step = 'warehouse') AS rows_loaded
        FROM pipeline_run r LEFT JOIN step_run s USING (run_id)
        GROUP BY r.run_id ORDER BY r.started_at DESC LIMIT 20"""), hide_index=True, width="stretch")
    st.subheader("Failed quality checks, latest run")
    failed = read("ops", """
        SELECT metric_id, check_name, severity, detail FROM quality_result
        WHERE NOT passed AND run_id = (SELECT run_id FROM pipeline_run ORDER BY started_at DESC LIMIT 1)""")
    if failed.empty:
        st.write("None")
    else:
        st.dataframe(failed, hide_index=True, width="stretch")
