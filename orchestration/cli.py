"""CLI entrypoint for running pipeline steps manually."""

import click
import structlog

logger = structlog.get_logger(__name__)


@click.group()
def main() -> None:
    """E-commerce ETL pipeline CLI."""


@main.command()
@click.option("--source", default="all", help="Which source to ingest (products|customers|orders|exchange_rates|countries|all)")
@click.option("--bronze-path", default="data/bronze", show_default=True)
def ingest(source: str, bronze_path: str) -> None:
    """Run ingestion for one or all sources."""
    import os
    os.makedirs(bronze_path, exist_ok=True)

    from ingestion.extractors.products import ProductsExtractor
    from ingestion.extractors.customers import CustomersExtractor
    from ingestion.extractors.orders import OrdersExtractor
    from ingestion.extractors.exchange_rates import ExchangeRatesExtractor
    from ingestion.extractors.countries import CountriesExtractor

    extractors = {
        "products":       lambda: ProductsExtractor(bronze_path=bronze_path).extract_and_save(),
        "customers":      lambda: CustomersExtractor(bronze_path=bronze_path).extract_and_save(),
        "orders":         lambda: OrdersExtractor(bronze_path=bronze_path).extract_and_save(),
        "exchange_rates": lambda: ExchangeRatesExtractor(bronze_path=bronze_path).extract_and_save(),
        "countries":      lambda: CountriesExtractor(bronze_path=bronze_path).extract_and_save(),
    }

    targets = list(extractors.keys()) if source == "all" else [source]
    for name in targets:
        if name not in extractors:
            click.echo(f"Unknown source: {name}", err=True)
            continue
        click.echo(f"Ingesting {name}...")
        path = extractors[name]()
        click.echo(f"  -> {path}")


@main.command()
@click.option("--duckdb-path", default="data/ecommerce.duckdb", show_default=True)
@click.option("--bronze-path", default="data/bronze", show_default=True)
def load(duckdb_path: str, bronze_path: str) -> None:
    """Load bronze JSON files into DuckDB."""
    from ingestion.loaders.bronze_loader import BronzeLoader

    with BronzeLoader(duckdb_path=duckdb_path, bronze_path=bronze_path) as loader:
        counts = loader.load_all()
        counts["order_items"] = loader.load_order_items()

    for table, n in counts.items():
        click.echo(f"  {table}: {n:,} rows")


@main.command()
@click.option("--target", default="dev", show_default=True)
def transform(target: str) -> None:
    """Run dbt build (silver + gold models)."""
    import subprocess, sys
    result = subprocess.run(
        ["dbt", "build", "--target", target, "--project-dir", "transformation", "--profiles-dir", "transformation"],
        check=False,
    )
    sys.exit(result.returncode)


@main.command()
def run_all() -> None:
    """Run full pipeline: ingest → load → transform."""
    from click.testing import CliRunner
    runner = CliRunner()
    for cmd in [ingest, load, transform]:
        result = runner.invoke(cmd, catch_exceptions=False)
        if result.exit_code != 0:
            click.echo(f"Step failed:\n{result.output}", err=True)
            raise SystemExit(result.exit_code)
        click.echo(result.output)
