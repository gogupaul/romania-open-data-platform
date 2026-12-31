-- Operational database: what ran, how long it took, what it produced.
CREATE TABLE IF NOT EXISTS pipeline_run (
    run_id      TEXT PRIMARY KEY,
    started_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at TIMESTAMPTZ,
    status      TEXT NOT NULL DEFAULT 'running' CHECK (status IN ('running', 'success', 'failed'))
);
CREATE TABLE IF NOT EXISTS step_run (
    run_id      TEXT NOT NULL REFERENCES pipeline_run,
    step        TEXT NOT NULL,
    status      TEXT NOT NULL,
    row_count   INT,
    error       TEXT,
    started_at  TIMESTAMPTZ NOT NULL,
    finished_at TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (run_id, step)
);
CREATE TABLE IF NOT EXISTS quality_result (
    run_id     TEXT NOT NULL REFERENCES pipeline_run,
    metric_id  TEXT NOT NULL,
    check_name TEXT NOT NULL,
    severity   TEXT NOT NULL,
    passed     BOOLEAN NOT NULL,
    detail     TEXT NOT NULL,
    PRIMARY KEY (run_id, metric_id, check_name)
);
