"""Load bronze JSON files into DuckDB bronze schema."""

import json
from pathlib import Path
from typing import Any

import duckdb
import structlog

logger = structlog.get_logger(__name__)


class BronzeLoader:
    """
    Reads date-partitioned JSON files from the bronze layer
    and loads them into DuckDB raw tables.
    """

    TABLES = ["products", "customers", "orders", "exchange_rates", "countries"]

    # Reference tables: load only the latest snapshot (full refresh each run)
    SNAPSHOT_TABLES = {"products", "customers", "exchange_rates", "countries"}
    # Transactional tables: accumulate all dates, deduplicate by primary key
    ACCUMULATE_TABLES = {"orders"}

    def __init__(self, duckdb_path: str = "data/ecommerce.duckdb", bronze_path: str = "data/bronze") -> None:
        self.duckdb_path = duckdb_path
        self.bronze_path = Path(bronze_path)
        self.conn = duckdb.connect(duckdb_path)
        self._init_schema()

    def _init_schema(self) -> None:
        self.conn.execute("CREATE SCHEMA IF NOT EXISTS bronze")

    def load_all(self) -> dict[str, int]:
        results = {}
        for table in self.TABLES:
            results[table] = self.load_table(table)
        return results

    def load_table(self, source: str) -> int:
        source_dir = self.bronze_path / source
        if not source_dir.exists():
            logger.warning("bronze.directory_missing", source=source)
            return 0

        json_files = sorted(source_dir.glob("*.json"))
        if not json_files:
            logger.warning("bronze.no_files", source=source)
            return 0

        # Reference tables: latest file only (full daily snapshot)
        # Transactional tables: all files accumulated
        if source in self.SNAPSHOT_TABLES:
            files_to_load = [json_files[-1]]
        else:
            files_to_load = json_files

        all_records: list[dict[str, Any]] = []
        for file in files_to_load:
            with open(file, encoding="utf-8") as f:
                envelope = json.load(f)
            all_records.extend(envelope.get("records", []))

        if not all_records:
            return 0

        # Flatten nested 'items' list in orders before loading
        if source == "orders":
            all_records = self._flatten_orders(all_records)

        import pandas as pd

        df = pd.json_normalize(all_records)

        # Deduplicate transactional tables by primary key to handle re-runs
        if source == "orders" and "order_id" in df.columns:
            df = df.drop_duplicates(subset=["order_id"])

        table_name = f"bronze.raw_{source}"
        self.conn.execute(f"DROP TABLE IF EXISTS {table_name}")
        self.conn.register("_tmp_df", df)
        self.conn.execute(f"CREATE TABLE {table_name} AS SELECT * FROM _tmp_df")
        self.conn.unregister("_tmp_df")

        count = len(df)
        logger.info("bronze.loaded", table=table_name, rows=count)
        return count

    @staticmethod
    def _flatten_orders(orders: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Separate order headers from line items for relational storage."""
        # Return order headers (items field dropped — loaded to separate table)
        return [{k: v for k, v in order.items() if k != "items"} for order in orders]

    def load_order_items(self) -> int:
        """Load order line items into their own bronze table."""
        source_dir = self.bronze_path / "orders"
        if not source_dir.exists():
            return 0

        items: list[dict[str, Any]] = []
        for file in sorted(source_dir.glob("*.json")):
            with open(file, encoding="utf-8") as f:
                envelope = json.load(f)
            for order in envelope.get("records", []):
                for item in order.get("items", []):
                    items.append({"order_id": order["order_id"], **item})

        if not items:
            return 0

        import pandas as pd

        df = pd.DataFrame(items)
        self.conn.execute("DROP TABLE IF EXISTS bronze.raw_order_items")
        self.conn.register("_tmp_items", df)
        self.conn.execute("CREATE TABLE bronze.raw_order_items AS SELECT * FROM _tmp_items")
        self.conn.unregister("_tmp_items")

        logger.info("bronze.loaded", table="bronze.raw_order_items", rows=len(df))
        return len(df)

    def close(self) -> None:
        self.conn.close()

    def __enter__(self) -> "BronzeLoader":
        return self

    def __exit__(self, *_: Any) -> None:
        self.close()
