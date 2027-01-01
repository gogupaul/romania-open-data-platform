# Romania open data platform

![Romania open data platform: headline result](docs/banner.png)

**Is Romania catching up with the EU on its economy, energy and transport?**

A small end-to-end data platform that answers this from two public APIs that need no key: orchestrated
ingestion, a Parquet data lake, a PostgreSQL star schema, a separate database for run metadata, a generated
report and a dashboard. No Docker required.

![Dashboard](docs/dashboard.png)

## Architecture

```mermaid
flowchart LR
    ES[Eurostat API] --> RAW
    WB[World Bank API] --> RAW
    subgraph Dagster["Dagster job 'refresh', weekly"]
        RAW[("Lake: raw<br/>Parquet, append-only")] --> CUR[("Lake: curated<br/>Parquet")]
        CUR --> QC{Quality checks}
        QC -->|pass| WH[("PostgreSQL<br/>star schema")]
        WH --> REP[Markdown report + charts]
    end
    WH --> APP[Streamlit dashboard]
    Dagster -.run, step and check results.-> OPS[("PostgreSQL<br/>ops database")]
    OPS --> APP
```

| Layer | What it holds | Code |
| --- | --- | --- |
| Raw | Each API response exactly as received, one file per metric per run | `sources.py`, `lake.py` |
| Curated | Typed rows: metric, geography, period, value, source flag | `lake.py` |
| Quality | Both geographies present, unique grain, plausible bounds, freshness (warning) | `quality.py` |
| Warehouse | `fact_observation` with `dim_metric`, `dim_geo`, `dim_period` | `sql/warehouse.sql` |
| Operations | `pipeline_run`, `step_run`, `quality_result` | `sql/ops.sql`, `ops.py` |
| Orchestration | Four Dagster assets, one job, one schedule | `definitions.py` |

Adding a metric is one entry in [`config.py`](src/roplatform/config.py).

![Dagster asset graph](docs/dagster.png)

## Run it

Needs [uv](https://docs.astral.sh/uv/). PostgreSQL 16 comes from the [`pgserver`](https://pypi.org/project/pgserver/)
Python wheel, so nothing is installed system-wide.

```bash
uv sync
uv run dagster job execute -m roplatform.definitions -j refresh   # one full run
uv run streamlit run src/roplatform/dashboard.py                  # dashboard
uv run dagster dev                                                # UI and scheduler
uv run pytest                                                     # offline tests
```

Data goes to `data/` (override with `PLATFORM_HOME`), the report to `docs/`. To keep Dagster's run history
between sessions, set `DAGSTER_HOME` to an absolute path of an existing folder.

The schedule (Mondays 06:00 Europe/Bucharest) fires only while `dagster dev` or a Dagster daemon is running.

## Findings

From the run of 31 December 2026 (563 observations, 13 metrics, 2005 onwards). The full tables are in
[`docs/findings.md`](docs/findings.md).

- **GDP per capita is converging.** In purchasing power standards it went from 55.9% of the EU average in
  2015 to 78.0% in 2025.
- **Weak growth and high inflation in 2025.** Real GDP grew 0.8% (EU 1.4%) and inflation averaged 6.8% (EU 2.5%).
  Unemployment was close to the EU level: 6.1% against 6.0%.
- **Household electricity jumped.** It rose from EUR 0.1918 to 0.2893 per kWh between the first and second half
  of 2025 (+51%). In the first half of 2026 it was 0.2836, level with the EU's 0.2832. The data shows the jump,
  not its cause.
- **The renewables lead is gone.** In 2015 Romania had 24.8% against the EU's 17.8%. In 2025 both were 26.6%.
- **Less import-dependent than the EU**, though more than before: 30.6% in 2025 (16.7% in 2015), EU 56.7%.
- **Road safety lags far behind.** 7.8 deaths per 100 000 people in 2024 against 4.4 in the EU.
- **Rail freight is losing share**, from 30.2% to 21.2% between 2014 and 2024 (EU: 18.8% to 16.6%).
- **Motorways grew** from 747 km in 2015 to 1,268 km in 2025.

**Cross-source check.** Eurostat (current-price PPS) and the World Bank (constant 2021 PPP dollars) put
Romania's GDP per capita within 1 percentage point of each other, relative to the EU, in 2020, 2021 and 2023.
In 2025 they differ: 78.0% against 74.4%. The two series use different price bases, so "share of the EU
average" depends on which one is quoted.

![Energy indicators](docs/energy.png)

## Design choices and trade-offs

- **Embedded PostgreSQL instead of DuckDB.** The warehouse and the run metadata behave like a real database
  server (two databases, transactions, constraints) without Docker. The cost: `pgserver` is a small third-party
  package that bundles PostgreSQL 16.2 and listens only on a local socket. `WAREHOUSE_DSN` and `OPS_DSN` can
  point at another server instead.
- **Full replace per metric, not upsert.** Sources revise and withdraw values. Each load deletes a metric's
  facts and inserts them again in one transaction, so the warehouse always matches the latest extract. Earlier
  values survive only in the raw layer.
- **Raw payloads stored as text inside Parquet.** Parsing can be fixed and replayed without calling the API
  again. It is less compact than raw JSON files.
- **pandas, not Spark.** A few hundred rows. The layering is what carries over to bigger data.
- **Checks block the load.** An impossible value fails the run and the warehouse keeps the previous data.
  Staleness only warns.
- **Own ops database next to Dagster's history.** Run results can be queried with SQL and do not depend on the
  orchestrator.

## Limitations

- No partitions, incremental loads or backfills: every run re-reads the whole history.
- The raw layer grows with every run and is never pruned.
- Materialising only some assets from the Dagster UI leaves that run marked `running` in the ops database,
  because the report step closes it.
- Comparisons are with the EU-27 aggregate only, not individual countries.
- Eurostat flags breaks in series, estimates and differing definitions on several series (road deaths, car
  share, electricity price among them). They are stored in the fact table and shown in chart tooltips; the
  report does not adjust for them.
- The EU motorway total stops in 2023 and is not compared, since absolute lengths are not comparable.
- If a process using the database is killed, the embedded PostgreSQL server can stay running. The next run
  reuses it. To stop it: `.venv/lib/python3.12/site-packages/pgserver/pginstall/bin/pg_ctl -D "$PWD/data/pgdata" stop`
- Developed and run on macOS (Apple silicon). Not tried on Windows. No Docker or Compose setup.

## Data sources and licences

- **Eurostat**: reuse, commercial or not, is authorised with the source acknowledged
  ([copyright notice](https://ec.europa.eu/eurostat/help/copyright-notice), which lists exceptions).
- **World Bank Open Data**: [CC BY 4.0](https://datacatalog.worldbank.org/public-licenses). The two indicators
  used (`NY.GDP.PCAP.PP.KD`, `EN.GHG.CO2.PC.CE.AR5`) are both marked CC BY 4.0.

Charts and tables here are derived from that data; the ratios are computed by this project. Test fixtures in
`tests/fixtures/` are trimmed API responses under the same terms.

The code is under the [MIT licence](LICENSE).
