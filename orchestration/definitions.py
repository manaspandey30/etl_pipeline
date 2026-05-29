"""Central Dagster definitions — assets, jobs, schedules, resources."""

import os
from pathlib import Path

from dagster import (
    Definitions,
    define_asset_job,
    ScheduleDefinition,
    AssetSelection,
    load_assets_from_modules,
)
from dagster_dbt import DbtCliResource

from orchestration.assets import bronze_assets
from orchestration.assets.dbt_assets import ecommerce_dbt_assets, dbt_project
from orchestration.assets.forecast_assets import gold_revenue_forecast
from orchestration.sensors.anomaly_sensor import revenue_anomaly_sensor

_DBT_PROFILES_DIR = Path(__file__).parent.parent / "transformation"

# ── Assets ───────────────────────────────────────────────────────────────────
bronze_asset_list = load_assets_from_modules([bronze_assets])

# ── Jobs ─────────────────────────────────────────────────────────────────────
full_pipeline_job = define_asset_job(
    name="full_etl_pipeline",
    selection=AssetSelection.all(),
    description="End-to-end ETL: ingest APIs → bronze → dbt silver/gold",
)

ingestion_only_job = define_asset_job(
    name="ingestion_only",
    selection=AssetSelection.groups("bronze"),
    description="Run ingestion layer only (bronze)",
)

# ── Schedules ─────────────────────────────────────────────────────────────────
daily_full_pipeline = ScheduleDefinition(
    name="daily_full_etl",
    cron_schedule="0 3 * * *",   # 3am UTC daily
    job=full_pipeline_job,
    execution_timezone="UTC",
)

# ── Resources ─────────────────────────────────────────────────────────────────
dbt_resource = DbtCliResource(
    project_dir=dbt_project,
    profiles_dir=str(_DBT_PROFILES_DIR),
    target=os.getenv("DBT_TARGET", "dev"),
)

# ── Definitions ───────────────────────────────────────────────────────────────
defs = Definitions(
    assets=[*bronze_asset_list, ecommerce_dbt_assets, gold_revenue_forecast],
    jobs=[full_pipeline_job, ingestion_only_job],
    schedules=[daily_full_pipeline],
    sensors=[revenue_anomaly_sensor],
    resources={"dbt": dbt_resource},
)
