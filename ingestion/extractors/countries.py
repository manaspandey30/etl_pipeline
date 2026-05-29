"""Extract country metadata from REST Countries API (restcountries.com)."""

from typing import Any

from ingestion.base import BaseExtractor


class CountriesExtractor(BaseExtractor):
    BASE_URL = "https://restcountries.com/v3.1"
    SOURCE_NAME = "countries"

    # Only pull fields we actually use downstream
    _FIELDS = "name,cca2,cca3,region,subregion,currencies,languages,population,timezones"

    def extract(self) -> list[dict[str, Any]]:
        raw = self._get(f"{self.BASE_URL}/all", params={"fields": self._FIELDS})
        return [self._normalize(c) for c in raw]

    @staticmethod
    def _normalize(raw: dict[str, Any]) -> dict[str, Any]:
        # Extract primary currency (first one if multiple)
        currencies = raw.get("currencies", {})
        primary_currency_code = next(iter(currencies), None)
        primary_currency_name = (
            currencies[primary_currency_code]["name"] if primary_currency_code else None
        )

        # Extract primary language
        languages = raw.get("languages", {})
        primary_language = next(iter(languages.values()), None)

        return {
            "country_code_2": raw.get("cca2"),
            "country_code_3": raw.get("cca3"),
            "country_name": raw["name"].get("common"),
            "official_name": raw["name"].get("official"),
            "region": raw.get("region"),
            "subregion": raw.get("subregion"),
            "primary_currency_code": primary_currency_code,
            "primary_currency_name": primary_currency_name,
            "primary_language": primary_language,
            "population": raw.get("population"),
            "timezones": raw.get("timezones", []),
        }
