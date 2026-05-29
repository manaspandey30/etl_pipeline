"""Extract product catalog from FakeStoreAPI (fakestoreapi.com)."""

from typing import Any

from ingestion.base import BaseExtractor


class ProductsExtractor(BaseExtractor):
    BASE_URL = "https://fakestoreapi.com"
    SOURCE_NAME = "products"

    def extract(self) -> list[dict[str, Any]]:
        products = self._get(f"{self.BASE_URL}/products")
        categories = self._get(f"{self.BASE_URL}/products/categories")

        # Enrich each product with a normalized category slug
        category_set = set(categories)
        for product in products:
            product["category_slug"] = product["category"].lower().replace(" ", "_")
            product["is_valid_category"] = product["category"] in category_set

        return products  # type: ignore[return-value]
