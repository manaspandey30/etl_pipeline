"""
Integration tests — run the full ingestion → load pipeline end-to-end.
These hit real filesystem but mock HTTP calls.
"""

import json
import pytest
from pathlib import Path
from unittest.mock import MagicMock, patch

import duckdb

from ingestion.extractors.products import ProductsExtractor
from ingestion.extractors.customers import CustomersExtractor
from ingestion.extractors.orders import OrdersExtractor
from ingestion.extractors.countries import CountriesExtractor
from ingestion.loaders.bronze_loader import BronzeLoader


MOCK_PRODUCTS = [
    {"id": i, "title": f"Product {i}", "price": float(i * 10),
     "category": "electronics", "description": "desc",
     "rating": {"rate": 4.0, "count": 100}}
    for i in range(1, 6)
]
MOCK_CATEGORIES = ["electronics"]

MOCK_USER = {
    "login": {"uuid": "uuid-001", "username": "user1"},
    "email": "user1@example.com",
    "name": {"first": "Test", "last": "User1"},
    "gender": "female",
    "dob": {"date": "1990-01-01T00:00:00.000Z", "age": 34},
    "phone": "555-0000",
    "location": {"country": "United States", "city": "NYC", "state": "NY", "postcode": "10001"},
    "nat": "US",
    "registered": {"date": "2020-01-01T00:00:00.000Z"},
    "picture": {"medium": "https://example.com/pic.jpg"},
}

MOCK_COUNTRIES = [{
    "name": {"common": "United States", "official": "United States of America"},
    "cca2": "US", "cca3": "USA", "region": "Americas", "subregion": "Northern America",
    "currencies": {"USD": {"name": "US Dollar", "symbol": "$"}},
    "languages": {"eng": "English"}, "population": 331000000, "timezones": ["UTC-05:00"],
}]


@pytest.fixture
def bronze_path(tmp_path):
    return tmp_path / "bronze"


@pytest.fixture
def duckdb_path(tmp_path):
    return str(tmp_path / "test.duckdb")


class TestFullIngestionPipeline:
    def test_products_extract_and_load(self, bronze_path, duckdb_path):
        extractor = ProductsExtractor(bronze_path=str(bronze_path))
        extractor._get = MagicMock(side_effect=[MOCK_PRODUCTS, MOCK_CATEGORIES])
        extractor.extract_and_save()

        with BronzeLoader(duckdb_path=duckdb_path, bronze_path=str(bronze_path)) as loader:
            count = loader.load_table("products")

        assert count == 5

        conn = duckdb.connect(duckdb_path)
        rows = conn.execute("SELECT COUNT(*) FROM bronze.raw_products").fetchone()
        conn.close()
        assert rows[0] == 5

    def test_orders_extract_creates_items(self, bronze_path, duckdb_path):
        extractor = OrdersExtractor(bronze_path=str(bronze_path), count=20)
        extractor.extract_and_save()

        with BronzeLoader(duckdb_path=duckdb_path, bronze_path=str(bronze_path)) as loader:
            loader.load_table("orders")
            items_count = loader.load_order_items()

        assert items_count > 0

    def test_countries_extract_and_load(self, bronze_path, duckdb_path):
        extractor = CountriesExtractor(bronze_path=str(bronze_path))
        extractor._get = MagicMock(return_value=MOCK_COUNTRIES)
        extractor.extract_and_save()

        with BronzeLoader(duckdb_path=duckdb_path, bronze_path=str(bronze_path)) as loader:
            count = loader.load_table("countries")

        assert count == 1
