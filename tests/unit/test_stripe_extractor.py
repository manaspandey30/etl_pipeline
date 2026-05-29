"""Unit tests for StripeOrdersExtractor — fully offline using mocks."""

import json
import os
from unittest.mock import MagicMock, patch

import pytest

from ingestion.extractors.stripe_orders import _map_payment_intent, extract_stripe_orders


def _make_pi(
    *,
    pi_id: str = "pi_test_001",
    amount: int = 15000,
    currency: str = "usd",
    status: str = "succeeded",
    metadata: dict | None = None,
) -> dict:
    return {
        "id": pi_id,
        "object": "payment_intent",
        "amount": amount,
        "currency": currency,
        "status": status,
        "payment_method_types": ["card"],
        "created": 1700000000,
        "customer": None,
        "metadata": metadata or {},
    }


# ── _map_payment_intent ───────────────────────────────────────────────────────

class TestMapPaymentIntent:
    def test_succeeded_maps_to_delivered(self):
        order = _map_payment_intent(_make_pi(status="succeeded"))
        assert order["status"] == "delivered"

    def test_canceled_maps_to_cancelled(self):
        order = _map_payment_intent(_make_pi(status="canceled"))
        assert order["status"] == "cancelled"

    def test_processing_maps_to_processing(self):
        order = _map_payment_intent(_make_pi(status="processing"))
        assert order["status"] == "processing"

    def test_amount_converted_from_cents(self):
        order = _map_payment_intent(_make_pi(amount=25050))
        assert order["total_amount"] == 250.50

    def test_currency_uppercased(self):
        order = _map_payment_intent(_make_pi(currency="eur"))
        assert order["currency"] == "EUR"

    def test_metadata_order_id_preferred(self):
        meta = {"order_id": "custom-uuid-123", "subtotal": "100.0", "item_count": "1"}
        order = _map_payment_intent(_make_pi(metadata=meta))
        assert order["order_id"] == "custom-uuid-123"

    def test_fallback_order_id_is_pi_id(self):
        order = _map_payment_intent(_make_pi(pi_id="pi_abc", metadata={}))
        assert order["order_id"] == "pi_abc"

    def test_items_parsed_from_metadata(self):
        items_json = json.dumps([{"id": 5, "qty": 2, "price": 29.99}])
        meta = {
            "order_id": "o1",
            "subtotal": "59.98",
            "item_count": "1",
            "items_json": items_json,
        }
        order = _map_payment_intent(_make_pi(metadata=meta))
        assert len(order["items"]) == 1
        assert order["items"][0]["product_id"] == 5
        assert order["items"][0]["quantity"] == 2

    def test_items_reconstructed_when_json_missing(self):
        meta = {"order_id": "o2", "subtotal": "50.0", "item_count": "2"}
        order = _map_payment_intent(_make_pi(metadata=meta))
        assert len(order["items"]) == 2

    def test_is_gift_true(self):
        meta = {"is_gift": "true"}
        order = _map_payment_intent(_make_pi(metadata=meta))
        assert order["is_gift"] is True

    def test_is_gift_false(self):
        order = _map_payment_intent(_make_pi(metadata={}))
        assert order["is_gift"] is False

    def test_schema_keys_match_faker_orders(self):
        expected_keys = {
            "order_id", "customer_id", "order_date", "status", "payment_method",
            "shipping_method", "shipping_cost", "currency", "subtotal", "tax_rate",
            "tax_amount", "total_amount", "items", "item_count", "shipped_at",
            "delivered_at", "shipping_address_country", "is_gift", "notes",
        }
        order = _map_payment_intent(_make_pi())
        assert set(order.keys()) == expected_keys

    def test_delivered_has_no_timestamps_for_cancelled(self):
        order = _map_payment_intent(_make_pi(status="canceled"))
        assert order["shipped_at"] is None
        assert order["delivered_at"] is None


# ── extract_stripe_orders (mocked) ───────────────────────────────────────────

class TestExtractStripeOrders:
    def _mock_stripe(self, pis: list[dict], has_more: bool = False):
        mock = MagicMock()
        mock.api_key = None
        mock.PaymentIntent.list.return_value = {"data": pis, "has_more": has_more}
        return mock

    @patch.dict(os.environ, {"STRIPE_API_KEY": "sk_test_fake"})
    def test_returns_mapped_orders(self):
        pis = [_make_pi(pi_id=f"pi_{i}") for i in range(3)]
        with patch("ingestion.extractors.stripe_orders._stripe_client") as mock_client:
            stripe_mod = self._mock_stripe(pis)
            mock_client.return_value = stripe_mod
            orders = extract_stripe_orders(limit=10)
        assert len(orders) == 3

    @patch.dict(os.environ, {"STRIPE_API_KEY": "sk_test_fake"})
    def test_empty_stripe_returns_empty_list(self):
        with patch("ingestion.extractors.stripe_orders._stripe_client") as mock_client:
            stripe_mod = self._mock_stripe([])
            mock_client.return_value = stripe_mod
            orders = extract_stripe_orders(limit=10)
        assert orders == []

    @patch.dict(os.environ, {"STRIPE_API_KEY": "sk_test_fake"})
    def test_limit_respected(self):
        # 5 PIs but limit=3
        pis = [_make_pi(pi_id=f"pi_{i}") for i in range(5)]
        with patch("ingestion.extractors.stripe_orders._stripe_client") as mock_client:
            stripe_mod = self._mock_stripe(pis[:3], has_more=True)
            mock_client.return_value = stripe_mod
            orders = extract_stripe_orders(limit=3)
        assert len(orders) == 3


# ── _stripe_client raises on bad key ─────────────────────────────────────────

class TestStripeClientValidation:
    def test_raises_on_live_key(self):
        with patch.dict(os.environ, {"STRIPE_API_KEY": "sk_live_should_fail"}):
            from ingestion.extractors.stripe_orders import _stripe_client
            with pytest.raises(ValueError, match="sk_test_"):
                _stripe_client()

    def test_raises_on_missing_key(self):
        env = {k: v for k, v in os.environ.items() if k != "STRIPE_API_KEY"}
        with patch.dict(os.environ, env, clear=True):
            from ingestion.extractors.stripe_orders import _stripe_client
            with pytest.raises(ValueError):
                _stripe_client()
