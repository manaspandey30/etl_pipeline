"""Base extractor with retry logic, structured logging, and schema validation."""

import hashlib
import json
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
import structlog
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
    before_sleep_log,
)

logger = structlog.get_logger(__name__)


class ExtractionError(Exception):
    pass


class BaseExtractor(ABC):
    """
    Abstract base for all API extractors.
    Provides: HTTP client, retry logic, structured logging, bronze persistence.
    """

    BASE_URL: str = ""
    SOURCE_NAME: str = ""

    def __init__(self, bronze_path: str = "data/bronze", timeout: float = 30.0) -> None:
        self.bronze_path = Path(bronze_path)
        self.client = httpx.Client(
            timeout=httpx.Timeout(timeout),
            headers={"Accept": "application/json", "User-Agent": "ecommerce-etl/1.0"},
            follow_redirects=True,
        )
        self.log = structlog.get_logger(self.__class__.__name__)

    def __enter__(self) -> "BaseExtractor":
        return self

    def __exit__(self, *_: Any) -> None:
        self.client.close()

    @retry(
        retry=retry_if_exception_type((httpx.HTTPStatusError, httpx.TransportError)),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        before_sleep=before_sleep_log(logger, "warning"),  # type: ignore[arg-type]
        reraise=True,
    )
    def _get(self, url: str, params: dict[str, Any] | None = None) -> Any:
        self.log.debug("http.get", url=url, params=params)
        response = self.client.get(url, params=params)
        response.raise_for_status()
        return response.json()

    @abstractmethod
    def extract(self) -> list[dict[str, Any]]:
        """Fetch records from the source and return as list of dicts."""

    def extract_and_save(self) -> Path:
        """Extract data, wrap with metadata, persist to bronze layer as JSON."""
        self.log.info("extraction.start", source=self.SOURCE_NAME)

        try:
            records = self.extract()
        except Exception as exc:
            self.log.error("extraction.failed", source=self.SOURCE_NAME, error=str(exc))
            raise ExtractionError(f"Failed to extract from {self.SOURCE_NAME}") from exc

        envelope = {
            "source": self.SOURCE_NAME,
            "extracted_at": datetime.now(timezone.utc).isoformat(),
            "record_count": len(records),
            "checksum": hashlib.md5(
                json.dumps(records, sort_keys=True).encode()
            ).hexdigest(),
            "records": records,
        }

        output_dir = self.bronze_path / self.SOURCE_NAME
        output_dir.mkdir(parents=True, exist_ok=True)

        # Partition by date for idempotent re-runs
        date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        output_path = output_dir / f"{date_str}.json"

        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(envelope, f, indent=2, default=str)

        self.log.info(
            "extraction.complete",
            source=self.SOURCE_NAME,
            records=len(records),
            path=str(output_path),
        )
        return output_path
