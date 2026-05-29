"""Extract orders from Stripe sandbox (test mode).

Workflow:
  1. Seed  — create test PaymentIntents in Stripe if STRIPE_SEED_ORDERS=true
  2. Extract — list PaymentIntents and map to our internal order schema
"""

import hashlib
import json
import os
import random
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import structlog

log = structlog.get_logger(__name__)

_SHIPPING_METHODS = ["standard", "express", "overnight", "free"]
_SHIPPING_COST_MAP = {"standard": 5.99, "express": 12.99, "overnight": 24.99, "free": 0.0}
_COUNTRIES = ["US", "GB", "DE", "CA", "AU", "FR", "JP", "SG", "NL", "BR"]

# Stripe status → our internal order status
_STATUS_MAP = {
    "succeeded": "delivered",
    "processing": "processing",
    "requires_capture": "shipped",
    "requires_payment_method": "pending",
    "requires_confirmation": "pending",
    "requires_action": "pending",
    "canceled": "cancelled",
}

# Stripe payment_method_types → our internal payment method
_PM_MAP = {
    "card": "credit_card",
    "paypal": "paypal",
    "link": "paypal",
    "bank_transfer": "bank_transfer",
    "sepa_debit": "bank_transfer",
    "us_bank_account": "bank_transfer",
}


def _stripe_client():
    """Return a configured Stripe module (sets api_key once)."""
    import stripe as _stripe
    api_key = os.environ.get("STRIPE_API_KEY", "")
    if not api_key.startswith("sk_test_"):
        raise ValueError(
            "STRIPE_API_KEY must be a Stripe test-mode secret key (sk_test_...)"
        )
    _stripe.api_key = api_key
    return _stripe


def _build_items(n_items: int, subtotal: float) -> list[dict[str, Any]]:
    """Reconstruct plausible line items from item count and subtotal."""
    items = []
    remaining = subtotal
    for i in range(n_items):
        is_last = i == n_items - 1
        line_total = round(remaining, 2) if is_last else round(remaining / (n_items - i) * random.uniform(0.7, 1.3), 2)
        line_total = max(0.01, min(line_total, remaining))
        remaining = round(remaining - line_total, 2)
        items.append({
            "order_item_id": str(uuid.uuid4()),
            "product_id": random.randint(1, 20),
            "quantity": 1,
            "unit_price": line_total,
            "discount_pct": 0,
            "discount_amount": 0.0,
            "line_total": line_total,
        })
    return items


def seed_stripe_orders(
    count: int,
    customer_ids: list[str] | None = None,
    days_back: int = 90,
) -> int:
    """Create *count* test PaymentIntents in the Stripe sandbox. Returns created count."""
    stripe = _stripe_client()

    if not customer_ids:
        customer_ids = [str(uuid.uuid4()) for _ in range(50)]

    currencies = ["usd", "eur", "gbp", "cad", "aud"]
    currency_weights = [0.50, 0.20, 0.12, 0.10, 0.08]

    # Test payment method tokens that Stripe recognises in test mode
    test_pms = ["pm_card_visa", "pm_card_mastercard", "pm_card_amex"]

    created = 0
    for _ in range(count):
        customer_id = random.choice(customer_ids)
        order_date = datetime.now(timezone.utc) - timedelta(days=random.randint(0, days_back))

        n_items = random.choices([1, 2, 3, 4, 5], weights=[0.40, 0.30, 0.15, 0.10, 0.05])[0]
        items, subtotal = _generate_items(n_items)
        shipping_method = random.choice(_SHIPPING_METHODS)
        shipping_cost = _SHIPPING_COST_MAP[shipping_method]
        tax_rate = random.choice([0.0, 0.05, 0.08, 0.10, 0.13])
        tax_amount = round(subtotal * tax_rate, 2)
        total_amount = round(subtotal + shipping_cost + tax_amount, 2)
        currency = random.choices(currencies, weights=currency_weights)[0]

        # Stripe amounts are in smallest currency unit (cents / pence)
        amount = max(50, int(total_amount * 100))  # minimum 50 cents

        # Store all order fields in metadata (max 50 keys, values ≤ 500 chars)
        meta: dict[str, str] = {
            "order_id": str(uuid.uuid4()),
            "internal_customer_id": customer_id,
            "order_date": order_date.isoformat(),
            "shipping_method": shipping_method,
            "shipping_cost": str(shipping_cost),
            "tax_rate": str(tax_rate),
            "tax_amount": str(tax_amount),
            "subtotal": str(round(subtotal, 2)),
            "item_count": str(n_items),
            "shipping_address_country": random.choice(_COUNTRIES),
            "is_gift": "true" if random.random() < 0.08 else "false",
        }
        # Compact items JSON (Stripe metadata value ≤ 500 chars)
        items_compact = json.dumps(
            [{"id": it["product_id"], "qty": it["quantity"], "price": it["unit_price"]} for it in items]
        )
        meta["items_json"] = items_compact[:500]

        # ~75% confirmed (succeeded), 15% processing, 10% cancelled
        outcome = random.choices(["succeeded", "processing", "canceled"], weights=[0.75, 0.15, 0.10])[0]

        try:
            params: dict[str, Any] = {
                "amount": amount,
                "currency": currency,
                "metadata": meta,
                "payment_method_types": ["card"],
            }
            if outcome == "succeeded":
                params["confirm"] = True
                params["payment_method"] = random.choice(test_pms)
            elif outcome == "canceled":
                pi = stripe.PaymentIntent.create(**params)
                stripe.PaymentIntent.cancel(pi["id"])
                created += 1
                continue

            stripe.PaymentIntent.create(**params)
            created += 1
        except Exception as exc:  # noqa: BLE001
            log.warning("stripe.seed.skip", error=str(exc))

    log.info("stripe.seed.done", created=created)
    return created


def _generate_items(n: int) -> tuple[list[dict[str, Any]], float]:
    """Generate n line items; returns (items, subtotal)."""
    items = []
    subtotal = 0.0
    for _ in range(n):
        product_id = random.randint(1, 20)
        quantity = random.randint(1, 3)
        unit_price = round(random.uniform(9.99, 299.99), 2)
        discount_pct = random.choices([0, 5, 10, 15, 20], weights=[0.60, 0.15, 0.12, 0.08, 0.05])[0]
        discount_amount = round(unit_price * quantity * (discount_pct / 100), 2)
        line_total = round(unit_price * quantity - discount_amount, 2)
        subtotal += line_total
        items.append({
            "order_item_id": str(uuid.uuid4()),
            "product_id": product_id,
            "quantity": quantity,
            "unit_price": unit_price,
            "discount_pct": discount_pct,
            "discount_amount": discount_amount,
            "line_total": line_total,
        })
    return items, round(subtotal, 2)


def _map_payment_intent(pi: dict[str, Any]) -> dict[str, Any]:
    """Map a Stripe PaymentIntent dict → our internal order schema."""
    meta = pi.get("metadata") or {}

    # Prefer our stored order_id; fall back to Stripe PI id
    order_id = meta.get("order_id") or pi["id"]
    customer_id = meta.get("internal_customer_id") or pi.get("customer") or str(uuid.uuid4())

    # Dates
    order_date_raw = meta.get("order_date")
    if order_date_raw:
        order_date = order_date_raw
    else:
        order_date = datetime.fromtimestamp(pi["created"], tz=timezone.utc).isoformat()

    # Amounts  (Stripe stores cents; divide by 100)
    currency = (pi.get("currency") or "usd").upper()
    total_amount = round(pi["amount"] / 100, 2)
    subtotal = float(meta.get("subtotal") or total_amount)
    shipping_cost = float(meta.get("shipping_cost") or 0.0)
    tax_rate = float(meta.get("tax_rate") or 0.0)
    tax_amount = float(meta.get("tax_amount") or 0.0)

    # Status
    stripe_status = pi.get("status", "")
    status = _STATUS_MAP.get(stripe_status, "pending")

    # Payment method
    pm_types = pi.get("payment_method_types") or ["card"]
    payment_method = _PM_MAP.get(pm_types[0], "credit_card")

    # Shipping
    shipping_method = meta.get("shipping_method") or "standard"
    shipping_address_country = meta.get("shipping_address_country") or "US"

    # Items
    item_count = int(meta.get("item_count") or 1)
    try:
        raw_items = json.loads(meta.get("items_json") or "[]")
        items = [
            {
                "order_item_id": str(uuid.uuid4()),
                "product_id": it.get("id", random.randint(1, 20)),
                "quantity": it.get("qty", 1),
                "unit_price": round(float(it.get("price", subtotal / item_count)), 2),
                "discount_pct": 0,
                "discount_amount": 0.0,
                "line_total": round(float(it.get("price", subtotal / item_count)) * it.get("qty", 1), 2),
            }
            for it in raw_items
        ] if raw_items else _build_items(item_count, subtotal)
    except (json.JSONDecodeError, TypeError):
        items = _build_items(item_count, subtotal)

    # Fulfillment timestamps
    cancelled = status == "cancelled"
    is_gift = meta.get("is_gift", "false").lower() == "true"

    order_dt = datetime.fromisoformat(order_date.replace("Z", "+00:00"))
    shipped_at = None
    delivered_at = None
    if status in ("shipped", "delivered") and not cancelled:
        shipped_at = (order_dt + timedelta(days=random.randint(1, 3))).isoformat()
    if status == "delivered" and not cancelled:
        delivered_at = (order_dt + timedelta(days=random.randint(4, 10))).isoformat()

    return {
        "order_id": order_id,
        "customer_id": customer_id,
        "order_date": order_date,
        "status": status,
        "payment_method": payment_method,
        "shipping_method": shipping_method,
        "shipping_cost": shipping_cost,
        "currency": currency,
        "subtotal": round(subtotal, 2),
        "tax_rate": tax_rate,
        "tax_amount": round(tax_amount, 2),
        "total_amount": total_amount,
        "items": items,
        "item_count": len(items),
        "shipped_at": shipped_at,
        "delivered_at": delivered_at,
        "shipping_address_country": shipping_address_country,
        "is_gift": is_gift,
        "notes": None,
    }


def extract_stripe_orders(limit: int = 500) -> list[dict[str, Any]]:
    """List PaymentIntents from Stripe and return mapped order records."""
    stripe = _stripe_client()
    orders: list[dict[str, Any]] = []
    last_id: str | None = None

    while len(orders) < limit:
        batch_size = min(100, limit - len(orders))
        params: dict[str, Any] = {"limit": batch_size}
        if last_id:
            params["starting_after"] = last_id

        response = stripe.PaymentIntent.list(**params)
        pis = response.get("data", [])
        if not pis:
            break

        for pi in pis:
            try:
                orders.append(_map_payment_intent(pi))
            except Exception as exc:  # noqa: BLE001
                log.warning("stripe.map.skip", pi_id=pi.get("id"), error=str(exc))

        if not response.get("has_more"):
            break
        last_id = pis[-1]["id"]

    log.info("stripe.extract.done", orders=len(orders))
    return orders


class StripeOrdersExtractor:
    """Drop-in replacement for OrdersExtractor backed by Stripe sandbox API."""

    SOURCE_NAME = "orders"

    def __init__(
        self,
        bronze_path: str = "data/bronze",
        customer_ids: list[str] | None = None,
        count: int | None = None,
    ) -> None:
        self.bronze_path = Path(bronze_path)
        self.customer_ids = customer_ids
        self.count = count or int(os.getenv("ORDERS_PER_RUN", "500"))

    def seed(self) -> int:
        """Seed Stripe sandbox. Called when STRIPE_SEED_ORDERS=true."""
        days_back = int(os.getenv("ORDER_DATE_RANGE_DAYS", "90"))
        log.info("stripe.seed.start", count=self.count)
        return seed_stripe_orders(self.count, self.customer_ids, days_back)

    def extract(self) -> list[dict[str, Any]]:
        return extract_stripe_orders(limit=self.count)

    def extract_and_save(self) -> Path:
        log.info("extraction.start", source=self.SOURCE_NAME, backend="stripe")

        if os.getenv("STRIPE_SEED_ORDERS", "false").lower() == "true":
            seeded = self.seed()
            log.info("stripe.seed.complete", seeded=seeded)

        records = self.extract()

        envelope = {
            "source": self.SOURCE_NAME,
            "extracted_at": datetime.now(timezone.utc).isoformat(),
            "record_count": len(records),
            "checksum": hashlib.md5(
                json.dumps(records, sort_keys=True, default=str).encode()
            ).hexdigest(),
            "records": records,
        }

        output_dir = self.bronze_path / self.SOURCE_NAME
        output_dir.mkdir(parents=True, exist_ok=True)

        date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        output_path = output_dir / f"{date_str}.json"

        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(envelope, f, indent=2, default=str)

        log.info("extraction.complete", source=self.SOURCE_NAME, records=len(records), path=str(output_path))
        return output_path
