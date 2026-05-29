"""Extract currency exchange rates from Frankfurter API (free, no key required)."""

from typing import Any

from ingestion.base import BaseExtractor


class ExchangeRatesExtractor(BaseExtractor):
    # Frankfurter API — free, no auth, backed by European Central Bank data
    BASE_URL = "https://api.frankfurter.app"
    SOURCE_NAME = "exchange_rates"

    TARGET_CURRENCIES = ["USD", "GBP", "CAD", "AUD", "INR", "JPY", "CHF", "SEK", "NOK", "CNY"]

    def extract(self) -> list[dict[str, Any]]:
        # Base is EUR by default; fetch rates for all target currencies
        data = self._get(
            f"{self.BASE_URL}/latest",
            params={"to": ",".join(self.TARGET_CURRENCIES)},
        )

        base = data["base"]   # EUR
        date = data["date"]

        return [
            {
                "base_currency": base,
                "target_currency": currency,
                "rate": rate,
                "rate_date": date,
                "is_usd_base": base == "USD",
            }
            for currency, rate in data["rates"].items()
        ]
