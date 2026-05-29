"""Generate realistic synthetic e-commerce orders using Faker."""

import os
import random
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from faker import Faker

fake = Faker()
Faker.seed(42)
random.seed(42)

ORDER_STATUSES = ["pending", "processing", "shipped", "delivered", "cancelled", "refunded"]
STATUS_WEIGHTS = [0.05, 0.10, 0.20, 0.50, 0.10, 0.05]

PAYMENT_METHODS = ["credit_card", "debit_card", "paypal", "apple_pay", "google_pay", "bank_transfer"]
PAYMENT_WEIGHTS = [0.35, 0.25, 0.20, 0.10, 0.07, 0.03]

SHIPPING_METHODS = ["standard", "express", "overnight", "free"]
SHIPPING_COST_MAP = {"standard": 5.99, "express": 12.99, "overnight": 24.99, "free": 0.0}

# Product IDs from FakeStoreAPI (1-20)
PRODUCT_IDS = list(range(1, 21))


def _random_date(days_back: int = 90) -> datetime:
    delta = timedelta(days=random.randint(0, days_back))
    return datetime.now(timezone.utc) - delta


def _generate_order_items() -> tuple[list[dict[str, Any]], float]:
    n_items = random.choices([1, 2, 3, 4, 5], weights=[0.40, 0.30, 0.15, 0.10, 0.05])[0]
    items = []
    subtotal = 0.0

    for _ in range(n_items):
        product_id = random.choice(PRODUCT_IDS)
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


def generate_orders(
    count: int | None = None,
    customer_ids: list[str] | None = None,
    days_back: int | None = None,
) -> list[dict[str, Any]]:
    count = count or int(os.getenv("ORDERS_PER_RUN", 500))
    days_back = days_back or int(os.getenv("ORDER_DATE_RANGE_DAYS", 90))

    # Fall back to random UUIDs if no real customer IDs provided
    if not customer_ids:
        customer_ids = [str(uuid.uuid4()) for _ in range(200)]

    orders = []
    for _ in range(count):
        order_id = str(uuid.uuid4())
        customer_id = random.choice(customer_ids)
        order_date = _random_date(days_back)
        status = random.choices(ORDER_STATUSES, weights=STATUS_WEIGHTS)[0]
        payment_method = random.choices(PAYMENT_METHODS, weights=PAYMENT_WEIGHTS)[0]
        shipping_method = random.choices(SHIPPING_METHODS)[0]
        shipping_cost = SHIPPING_COST_MAP[shipping_method]
        currency = random.choices(["USD", "EUR", "GBP", "CAD", "AUD"], weights=[0.50, 0.20, 0.12, 0.10, 0.08])[0]

        items, subtotal = _generate_order_items()
        tax_rate = random.choice([0.0, 0.05, 0.08, 0.10, 0.13, 0.20])
        tax_amount = round(subtotal * tax_rate, 2)
        total_amount = round(subtotal + shipping_cost + tax_amount, 2)

        shipped_at = None
        delivered_at = None
        if status in ("shipped", "delivered"):
            shipped_at = (order_date + timedelta(days=random.randint(1, 3))).isoformat()
        if status == "delivered":
            delivered_at = (order_date + timedelta(days=random.randint(4, 10))).isoformat()

        orders.append({
            "order_id": order_id,
            "customer_id": customer_id,
            "order_date": order_date.isoformat(),
            "status": status,
            "payment_method": payment_method,
            "shipping_method": shipping_method,
            "shipping_cost": shipping_cost,
            "currency": currency,
            "subtotal": subtotal,
            "tax_rate": tax_rate,
            "tax_amount": tax_amount,
            "total_amount": total_amount,
            "items": items,
            "item_count": len(items),
            "shipped_at": shipped_at,
            "delivered_at": delivered_at,
            "shipping_address_country": fake.country_code(),
            "is_gift": random.random() < 0.08,
            "notes": fake.sentence() if random.random() < 0.05 else None,
        })

    return orders


class OrdersExtractor:
    """Wraps generate_orders to match the BaseExtractor interface for Dagster assets."""

    SOURCE_NAME = "orders"

    def __init__(
        self,
        bronze_path: str = "data/bronze",
        customer_ids: list[str] | None = None,
        count: int | None = None,
    ) -> None:
        import hashlib
        import json
        from datetime import datetime, timezone
        from pathlib import Path

        self.bronze_path = Path(bronze_path)
        self.customer_ids = customer_ids
        self.count = count
        self._hashlib = hashlib
        self._json = json
        self._datetime = datetime
        self._timezone = timezone

    def extract(self) -> list[dict[str, Any]]:
        return generate_orders(count=self.count, customer_ids=self.customer_ids)

    def extract_and_save(self) -> "Path":
        import hashlib
        import json
        from datetime import datetime, timezone
        from pathlib import Path

        import structlog
        log = structlog.get_logger(self.__class__.__name__)
        log.info("extraction.start", source=self.SOURCE_NAME)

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
