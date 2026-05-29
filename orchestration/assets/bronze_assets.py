"""Dagster assets for the bronze (raw ingestion) layer."""

import os
from pathlib import Path

import structlog
from dagster import asset, AssetExecutionContext, Output, MetadataValue

from ingestion.extractors.products import ProductsExtractor
from ingestion.extractors.customers import CustomersExtractor
from ingestion.extractors.orders import OrdersExtractor
from ingestion.extractors.stripe_orders import StripeOrdersExtractor
from ingestion.extractors.exchange_rates import ExchangeRatesExtractor
from ingestion.extractors.countries import CountriesExtractor
from ingestion.loaders.bronze_loader import BronzeLoader

logger = structlog.get_logger(__name__)

_BRONZE_PATH = os.getenv("BRONZE_PATH", "data/bronze")
_DUCKDB_PATH = os.getenv("DUCKDB_PATH", "data/ecommerce.duckdb")


@asset(group_name="bronze", tags={"layer": "bronze"})
def bronze_products(context: AssetExecutionContext) -> Output[Path]:
    with ProductsExtractor(bronze_path=_BRONZE_PATH) as extractor:
        path = extractor.extract_and_save()
    context.log.info(f"Products saved to {path}")
    return Output(path, metadata={"path": MetadataValue.path(str(path))})


@asset(group_name="bronze", tags={"layer": "bronze"})
def bronze_customers(context: AssetExecutionContext) -> Output[Path]:
    with CustomersExtractor(bronze_path=_BRONZE_PATH) as extractor:
        path = extractor.extract_and_save()
    context.log.info(f"Customers saved to {path}")
    return Output(path, metadata={"path": MetadataValue.path(str(path))})


@asset(group_name="bronze", tags={"layer": "bronze"})
def bronze_exchange_rates(context: AssetExecutionContext) -> Output[Path]:
    with ExchangeRatesExtractor(bronze_path=_BRONZE_PATH) as extractor:
        path = extractor.extract_and_save()
    context.log.info(f"Exchange rates saved to {path}")
    return Output(path, metadata={"path": MetadataValue.path(str(path))})


@asset(group_name="bronze", tags={"layer": "bronze"})
def bronze_countries(context: AssetExecutionContext) -> Output[Path]:
    with CountriesExtractor(bronze_path=_BRONZE_PATH) as extractor:
        path = extractor.extract_and_save()
    context.log.info(f"Countries saved to {path}")
    return Output(path, metadata={"path": MetadataValue.path(str(path))})


def _orders_extractor(bronze_path: str) -> "OrdersExtractor | StripeOrdersExtractor":
    """Return Stripe extractor when STRIPE_API_KEY is set, else Faker."""
    if os.getenv("STRIPE_API_KEY", "").startswith("sk_test_"):
        return StripeOrdersExtractor(bronze_path=bronze_path)
    return OrdersExtractor(bronze_path=bronze_path)


@asset(
    group_name="bronze",
    tags={"layer": "bronze"},
    deps=["bronze_customers"],  # Orders reference customer IDs
)
def bronze_orders(context: AssetExecutionContext) -> Output[Path]:
    extractor = _orders_extractor(_BRONZE_PATH)
    backend = "stripe" if isinstance(extractor, StripeOrdersExtractor) else "faker"
    context.log.info(f"Orders backend: {backend}")
    path = extractor.extract_and_save()
    context.log.info(f"Orders saved to {path}")
    return Output(path, metadata={
        "path": MetadataValue.path(str(path)),
        "backend": MetadataValue.text(backend),
    })


@asset(
    group_name="bronze",
    tags={"layer": "bronze"},
    deps=["bronze_products", "bronze_customers", "bronze_orders", "bronze_exchange_rates", "bronze_countries"],
)
def bronze_loaded_to_duckdb(context: AssetExecutionContext) -> Output[dict]:
    with BronzeLoader(duckdb_path=_DUCKDB_PATH, bronze_path=_BRONZE_PATH) as loader:
        counts = loader.load_all()
        counts["order_items"] = loader.load_order_items()

    context.log.info(f"Bronze load complete: {counts}")
    return Output(
        counts,
        metadata={k: MetadataValue.int(v) for k, v in counts.items()},
    )
