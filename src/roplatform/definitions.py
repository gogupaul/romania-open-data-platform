"""Dagster wiring: four assets, one job and a weekly schedule."""

import dagster as dg

from . import pipeline


@dg.asset(group_name="lake")
def raw_payloads(context: dg.AssetExecutionContext) -> list[str]:
    """API responses as received, one Parquet file per metric per run."""
    return pipeline.extract_raw(context.run.run_id)


@dg.asset(group_name="lake")
def curated_observations(context: dg.AssetExecutionContext, raw_payloads: list[str]) -> str:
    """Typed, quality-checked observations."""
    return pipeline.build_curated(context.run.run_id, raw_payloads)


@dg.asset(group_name="warehouse")
def star_schema(context: dg.AssetExecutionContext, curated_observations: str) -> int:
    """Dimensions and fact table in PostgreSQL."""
    return pipeline.load_warehouse(context.run.run_id, curated_observations)


@dg.asset(group_name="serving", deps=[star_schema])
def findings_report(context: dg.AssetExecutionContext) -> str:
    """Markdown report and charts generated from the warehouse."""
    return pipeline.build_report(context.run.run_id)


refresh = dg.define_asset_job("refresh", selection="*", executor_def=dg.in_process_executor)

# Sources publish at most a few times a month, so weekly is plenty.
weekly = dg.ScheduleDefinition(
    job=refresh,
    cron_schedule="0 6 * * 1",
    execution_timezone="Europe/Bucharest",
    default_status=dg.DefaultScheduleStatus.RUNNING,
)

defs = dg.Definitions(
    assets=[raw_payloads, curated_observations, star_schema, findings_report],
    jobs=[refresh],
    schedules=[weekly],
)
