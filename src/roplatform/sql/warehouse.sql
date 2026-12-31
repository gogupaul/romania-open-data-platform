-- Star schema: one fact table, grain = (metric, geography, period).
CREATE TABLE IF NOT EXISTS dim_metric (
    metric_key  SERIAL PRIMARY KEY,
    metric_id   TEXT NOT NULL UNIQUE,
    name        TEXT NOT NULL,
    domain      TEXT NOT NULL,
    unit        TEXT NOT NULL,
    source      TEXT NOT NULL,
    source_code TEXT NOT NULL,
    comparable  BOOLEAN NOT NULL
);
CREATE TABLE IF NOT EXISTS dim_geo (
    geo_key SERIAL PRIMARY KEY,
    code    TEXT NOT NULL UNIQUE,
    name    TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS dim_period (
    period_key SERIAL PRIMARY KEY,
    period     TEXT NOT NULL UNIQUE,
    year       INT NOT NULL,
    half       INT,
    period_end DATE NOT NULL
);
CREATE TABLE IF NOT EXISTS fact_observation (
    metric_key INT NOT NULL REFERENCES dim_metric,
    geo_key    INT NOT NULL REFERENCES dim_geo,
    period_key INT NOT NULL REFERENCES dim_period,
    value      DOUBLE PRECISION NOT NULL,
    flag       TEXT NOT NULL DEFAULT '',  -- Eurostat status: b=break, e=estimate, p=provisional
    run_id     TEXT NOT NULL,
    PRIMARY KEY (metric_key, geo_key, period_key)
);
CREATE OR REPLACE VIEW v_observation AS
SELECT m.metric_id, m.name AS metric, m.domain, m.unit, m.source, m.source_code, m.comparable,
       g.code AS geo, g.name AS geo_name, p.period, p.year, p.half, p.period_end, f.value, f.flag,
       -- middle of the period, so that 2025 is drawn at 2025 and not on the 2026 tick
       make_date(p.year, CASE p.half WHEN 1 THEN 4 WHEN 2 THEN 10 ELSE 7 END, 1) AS plot_date
FROM fact_observation f
JOIN dim_metric m USING (metric_key)
JOIN dim_geo g USING (geo_key)
JOIN dim_period p USING (period_key);
-- Romania next to the EU for every period where both published a value.
CREATE OR REPLACE VIEW v_ro_vs_eu AS
SELECT ro.metric_id, ro.metric, ro.domain, ro.unit, ro.period, ro.period_end,
       ro.value AS ro_value, eu.value AS eu_value, ro.flag AS ro_flag, eu.flag AS eu_flag, ro.plot_date
FROM v_observation ro
JOIN v_observation eu ON eu.metric_id = ro.metric_id AND eu.period = ro.period AND eu.geo = 'EU27_2020'
WHERE ro.geo = 'RO' AND ro.comparable;
