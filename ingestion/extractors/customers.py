"""Extract synthetic customer profiles from RandomUser API (randomuser.me)."""

import os
from typing import Any

from ingestion.base import BaseExtractor


class CustomersExtractor(BaseExtractor):
    BASE_URL = "https://randomuser.me/api"
    SOURCE_NAME = "customers"

    # Default to 200 customers; can be overridden via env
    _DEFAULT_COUNT = 200

    def __init__(self, count: int | None = None, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.count = count or int(os.getenv("CUSTOMER_COUNT", self._DEFAULT_COUNT))

    def extract(self) -> list[dict[str, Any]]:
        # RandomUser returns up to 5000 per request; batch to stay safe
        batch_size = 500
        results: list[dict[str, Any]] = []
        remaining = self.count

        while remaining > 0:
            fetch = min(batch_size, remaining)
            data = self._get(
                self.BASE_URL,
                params={"results": fetch, "nat": "us,gb,ca,au,de,fr,in", "seed": "etl42"},
            )
            results.extend(data.get("results", []))
            remaining -= fetch

        # Flatten nested structure for easier downstream handling
        return [self._flatten(r) for r in results]

    @staticmethod
    def _flatten(raw: dict[str, Any]) -> dict[str, Any]:
        return {
            "customer_id": raw["login"]["uuid"],
            "username": raw["login"]["username"],
            "email": raw["email"],
            "first_name": raw["name"]["first"],
            "last_name": raw["name"]["last"],
            "gender": raw["gender"],
            "date_of_birth": raw["dob"]["date"],
            "age": raw["dob"]["age"],
            "phone": raw["phone"],
            "country": raw["location"]["country"],
            "country_code": raw["nat"],
            "city": raw["location"]["city"],
            "state": raw["location"]["state"],
            "postcode": str(raw["location"]["postcode"]),
            "registered_at": raw["registered"]["date"],
            "picture_url": raw["picture"]["medium"],
        }
