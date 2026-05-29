"""Unit tests for all extractors — mocked HTTP, no real API calls."""

import json
import pytest
from unittest.mock import MagicMock, patch
from pathlib import Path

from ingestion.extractors.products import ProductsExtractor
from ingestion.extractors.customers import CustomersExtractor
from ingestion.extractors.orders import OrdersExtractor, generate_orders
from ingestion.extractors.countries import CountriesExtractor


# ── Products ──────────────────────────────────────────────────────────────────

MOCK_PRODUCTS = [
    {"id": 1, "title": "Test Shirt", "price": 29.99, "category": "men's clothing",
     "description": "A fine shirt", "rating": {"rate": 4.2, "count": 150}},
    {"id": 2, "title": "Test Laptop", "price": 999.0, "category": "electronics",
     "description": "Fast laptop", "rating": {"rate": 4.8, "count": 350}},
]

MOCK_CATEGORIES = ["men's clothing", "electronics", "women's clothing", "jewelery"]


class TestProductsExtractor:
    def test_extract_enriches_category_slug(self, tmp_path):
        extractor = ProductsExtractor(bronze_path=str(tmp_path))
        extractor._get = MagicMock(side_effect=[MOCK_PRODUCTS, MOCK_CATEGORIES])

        results = extractor.extract()

        assert len(results) == 2
        assert results[0]["category_slug"] == "men's_clothing"
        assert results[0]["is_valid_category"] is True

    def test_extract_and_save_writes_json(self, tmp_path):
        extractor = ProductsExtractor(bronze_path=str(tmp_path))
        extractor._get = MagicMock(side_effect=[MOCK_PRODUCTS, MOCK_CATEGORIES])

        path = extractor.extract_and_save()

        assert path.exists()
        envelope = json.loads(path.read_text())
        assert envelope["source"] == "products"
        assert envelope["record_count"] == 2
        assert "checksum" in envelope

    def test_extract_and_save_is_idempotent(self, tmp_path):
        extractor = ProductsExtractor(bronze_path=str(tmp_path))
        extractor._get = MagicMock(side_effect=[MOCK_PRODUCTS, MOCK_CATEGORIES] * 2)

        path1 = extractor.extract_and_save()
        path2 = extractor.extract_and_save()

        # Same date partition — overwrites, not appends
        assert path1 == path2


# ── Customers ─────────────────────────────────────────────────────────────────

MOCK_USER = {
    "login": {"uuid": "abc-123", "username": "testuser"},
    "email": "test@example.com",
    "name": {"first": "Jane", "last": "Doe"},
    "gender": "female",
    "dob": {"date": "1990-05-15T00:00:00.000Z", "age": 34},
    "phone": "555-1234",
    "location": {"country": "United States", "city": "Austin", "state": "Texas", "postcode": "78701"},
    "nat": "US",
    "registered": {"date": "2020-01-10T00:00:00.000Z"},
    "picture": {"medium": "https://example.com/pic.jpg"},
}


class TestCustomersExtractor:
    def test_flatten_produces_expected_keys(self, tmp_path):
        extractor = CustomersExtractor(count=1, bronze_path=str(tmp_path))
        flat = extractor._flatten(MOCK_USER)

        assert flat["customer_id"] == "abc-123"
        assert flat["email"] == "test@example.com"
        assert flat["country_code"] == "US"
        assert flat["age"] == 34

    def test_extract_calls_api_with_correct_params(self, tmp_path):
        extractor = CustomersExtractor(count=1, bronze_path=str(tmp_path))
        extractor._get = MagicMock(return_value={"results": [MOCK_USER]})

        results = extractor.extract()

        assert len(results) == 1
        extractor._get.assert_called_once()
        call_params = extractor._get.call_args[1]["params"]
        assert call_params["results"] == 1


# ── Orders ────────────────────────────────────────────────────────────────────

class TestOrdersGenerator:
    def test_generates_correct_count(self):
        orders = generate_orders(count=10)
        assert len(orders) == 10

    def test_order_has_required_fields(self):
        orders = generate_orders(count=1)
        order = orders[0]
        required = {"order_id", "customer_id", "order_date", "status", "total_amount", "items"}
        assert required.issubset(order.keys())

    def test_total_amount_is_positive(self):
        orders = generate_orders(count=50)
        assert all(o["total_amount"] > 0 for o in orders)

    def test_item_counts_match_items_list(self):
        orders = generate_orders(count=50)
        assert all(o["item_count"] == len(o["items"]) for o in orders)

    def test_line_totals_are_consistent(self):
        orders = generate_orders(count=20)
        for order in orders:
            for item in order["items"]:
                expected = round(item["unit_price"] * item["quantity"] - item["discount_amount"], 2)
                assert abs(item["line_total"] - expected) < 0.01

    def test_valid_statuses(self):
        from ingestion.extractors.orders import ORDER_STATUSES
        orders = generate_orders(count=100)
        assert all(o["status"] in ORDER_STATUSES for o in orders)


# ── Countries ─────────────────────────────────────────────────────────────────

MOCK_COUNTRY = {
    "name": {"common": "Germany", "official": "Federal Republic of Germany"},
    "cca2": "DE",
    "cca3": "DEU",
    "region": "Europe",
    "subregion": "Western Europe",
    "currencies": {"EUR": {"name": "Euro", "symbol": "€"}},
    "languages": {"deu": "German"},
    "population": 83240525,
    "timezones": ["UTC+01:00"],
}


class TestCountriesExtractor:
    def test_normalize_extracts_primary_currency(self, tmp_path):
        result = CountriesExtractor(bronze_path=str(tmp_path))._normalize(MOCK_COUNTRY)
        assert result["primary_currency_code"] == "EUR"
        assert result["primary_currency_name"] == "Euro"

    def test_normalize_extracts_region(self, tmp_path):
        result = CountriesExtractor(bronze_path=str(tmp_path))._normalize(MOCK_COUNTRY)
        assert result["region"] == "Europe"
        assert result["country_code_2"] == "DE"

    def test_extract_calls_api(self, tmp_path):
        extractor = CountriesExtractor(bronze_path=str(tmp_path))
        extractor._get = MagicMock(return_value=[MOCK_COUNTRY])

        results = extractor.extract()

        assert len(results) == 1
        assert results[0]["country_name"] == "Germany"
