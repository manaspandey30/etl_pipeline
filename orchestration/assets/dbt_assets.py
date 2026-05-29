"""Dagster dbt assets — Silver and Gold layers powered by dbt-core."""

import os
from pathlib import Path

from dagster import AssetExecutionContext
from dagster_dbt import DbtCliResource, dbt_assets, DbtProject

DBT_PROJECT_DIR = Path(__file__).parent.parent.parent / "transformation"
DBT_PROFILES_DIR = DBT_PROJECT_DIR

dbt_project = DbtProject(
    project_dir=DBT_PROJECT_DIR,
    profiles_dir=DBT_PROFILES_DIR,
)
dbt_project.prepare_if_dev()

dbt_resource = DbtCliResource(
    project_dir=dbt_project,
    profiles_dir=str(DBT_PROFILES_DIR),
    target=os.getenv("DBT_TARGET", "dev"),
)


@dbt_assets(
    manifest=dbt_project.manifest_path,
    dagster_dbt_translator=None,
)
def ecommerce_dbt_assets(context: AssetExecutionContext, dbt: DbtCliResource):
    yield from dbt.cli(["build"], context=context).stream()
