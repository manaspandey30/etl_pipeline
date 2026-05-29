"""Unit tests for the BronzeLoader."""

import json
import pytest
from pathlib import Path

from ingestion.loaders.bronze_loader import BronzeLoader


def _write_bronze_fixture(bronze_path: Path, source: str, records: list) -> None:
    source_dir = bronze_path / source
    source_dir.mkdir(parents=True, exist_ok=True)
    envelope = {
        "source": source,
        "extracted_at": "2024-01-15T03:00:00+00:00",
        "record_count": len(records),
        "checksum": "abc123",
        "records": records,
    }
    (source_dir / "2024-01-15.json").write_text(json.dumps(envelope))


class TestBronzeLoader:
    def test_loads_products(self, tmp_path):
        bronze_path = tmp_path / "bronze"
        duckdb_path = str(tmp_path / "test.duckdb")

        _write_bronze_fixture(bronze_path, "products", [
            {"id": 1, "title": "Shirt", "price": 19.99, "category": "clothing",
             "description": "nice", "rating": {"rate": 4.0, "count": 100},
             "category_slug": "clothing", "is_valid_category": True},
        ])

        with BronzeLoader(duckdb_path=duckdb_path, bronze_path=str(bronze_path)) as loader:
            count = loader.load_table("products")

        assert count == 1

    def test_load_all_returns_counts(self, tmp_path):
        bronze_path = tmp_path / "bronze"
        duckdb_path = str(tmp_path / "test.duckdb")

        for source in BronzeLoader.TABLES:
            _write_bronze_fixture(bronze_path, source, [{"id": i} for i in range(3)])

        with BronzeLoader(duckdb_path=duckdb_path, bronze_path=str(bronze_path)) as loader:
            counts = loader.load_all()

        assert all(counts[s] == 3 for s in BronzeLoader.TABLES)

    def test_load_order_items(self, tmp_path):
        bronze_path = tmp_path / "bronze"
        duckdb_path = str(tmp_path / "test.duckdb")

        orders_with_items = [{
            "order_id": "ord-001",
            "customer_id": "cust-001",
            "order_date": "2024-01-01",
            "status": "delivered",
            "items": [
                {"order_item_id": "item-001", "product_id": 1, "quantity": 2,
                 "unit_price": 19.99, "discount_pct": 0, "discount_amount": 0, "line_total": 39.98},
            ],
        }]
        _write_bronze_fixture(bronze_path, "orders", orders_with_items)

        with BronzeLoader(duckdb_path=duckdb_path, bronze_path=str(bronze_path)) as loader:
            count = loader.load_order_items()

        assert count == 1

    def test_missing_directory_returns_zero(self, tmp_path):
        duckdb_path = str(tmp_path / "test.duckdb")
        with BronzeLoader(duckdb_path=duckdb_path, bronze_path=str(tmp_path / "empty")) as loader:
            count = loader.load_table("products")
        assert count == 0
