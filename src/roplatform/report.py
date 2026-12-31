"""Generate docs/findings.md and its charts from the warehouse. Every number comes from SQL."""

from datetime import UTC, datetime
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import psycopg

from .warehouse import query

# Latest period both published, and the period closest to ten years earlier.
SUMMARY_SQL = """
WITH latest AS (
    SELECT DISTINCT ON (metric_id) * FROM v_ro_vs_eu ORDER BY metric_id, period_end DESC
)
SELECT l.domain, l.metric_id, l.metric, l.unit, l.period, l.ro_value, l.eu_value,
       b.period AS base_period, b.ro_value AS ro_base, b.eu_value AS eu_base
FROM latest l
LEFT JOIN v_ro_vs_eu b ON b.metric_id = l.metric_id
     AND b.period_end = (l.period_end - INTERVAL '10 years')::date
ORDER BY l.domain, l.metric
"""


def summary(conn: psycopg.Connection) -> pd.DataFrame:
    return query(conn, SUMMARY_SQL)


def number(value, unit: str) -> str:
    if pd.isna(value):
        return "n/a"
    if abs(value) >= 1000:
        return f"{value:,.0f}"
    return f"{value:.4f}" if unit.startswith("EUR") else f"{value:.0f}" if unit == "km" else f"{value:.1f}"


def markdown_table(header: list[str], rows: list[list[str]]) -> str:
    lines = [header, ["---"] * len(header), *rows]
    return "\n".join("| " + " | ".join(line) + " |" for line in lines)


def chart(history: pd.DataFrame, title: str, path: Path) -> None:
    metrics = list(history["metric"].unique())
    fig, axes = plt.subplots(len(metrics), 1, figsize=(8, 2.4 * len(metrics)), squeeze=False)
    for ax, metric in zip(axes[:, 0], metrics, strict=True):
        rows = history[history["metric"] == metric]
        ax.plot(rows["plot_date"], rows["ro_value"], label="Romania", color="#c8102e")
        ax.plot(rows["plot_date"], rows["eu_value"], label="EU-27", color="#003399")
        ax.set_title(f"{metric} ({rows['unit'].iloc[0]})", fontsize=10, loc="left")
        ax.grid(alpha=0.3)
    axes[0, 0].legend(frameon=False, fontsize=8)
    fig.suptitle(title)
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)


def build(conn: psycopg.Connection, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    table = summary(conn)
    history = query(conn, "SELECT * FROM v_ro_vs_eu ORDER BY domain, metric, period_end")

    parts = [
        "# Romania vs the EU-27: latest figures",
        (f"Generated {datetime.now(UTC):%Y-%m-%d %H:%M} UTC from the warehouse. "
         "Sources: Eurostat and World Bank Open Data; tables, charts and ratios are computed here."),
    ]
    for domain, rows in table.groupby("domain"):
        body = [[r.metric, r.unit, r.period, number(r.ro_value, r.unit), number(r.eu_value, r.unit),
                 r.base_period or "n/a", number(r.ro_base, r.unit), number(r.eu_base, r.unit)]
                for r in rows.itertuples()]
        header = ["Metric", "Unit", "Period", "RO", "EU", "Base period", "RO then", "EU then"]
        chart(history[history["domain"] == domain], domain.title(), out_dir / f"{domain}.png")
        parts += [f"## {domain.title()}", markdown_table(header, body), f"![{domain}]({domain}.png)"]

    motorway = query(conn, "SELECT period, value FROM v_observation WHERE metric_id = 'motorway_length' "
                           "AND geo = 'RO' ORDER BY period_end DESC LIMIT 11")
    if not motorway.empty:
        parts += ["## Motorway length, Romania", markdown_table(
            ["Year", "km"], [[r.period, number(r.value, "km")] for r in motorway.iloc[::-1].itertuples()])]

    reconciliation = query(conn, """
        SELECT a.period, a.ro_value / a.eu_value AS eurostat, b.ro_value / b.eu_value AS worldbank
        FROM v_ro_vs_eu a JOIN v_ro_vs_eu b USING (period)
        WHERE a.metric_id = 'gdp_per_capita_pps' AND b.metric_id = 'gdp_per_capita_ppp_wb'
        ORDER BY period DESC LIMIT 6""")
    if not reconciliation.empty:
        parts += [
            "## Cross-source check: Romanian GDP per capita as a share of the EU",
            markdown_table(["Year", "Eurostat (PPS)", "World Bank (PPP)"], [
                [r.period, f"{r.eurostat:.1%}", f"{r.worldbank:.1%}"]
                for r in reconciliation.iloc[::-1].itertuples()]),
        ]
    path = out_dir / "findings.md"
    path.write_text("\n\n".join(parts) + "\n")
    return path
