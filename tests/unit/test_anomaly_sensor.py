"""
Unit tests for the revenue anomaly sensor.

All tests use an in-memory DuckDB seeded with controlled data —
no dependency on the real pipeline or data files.
"""

import pytest
import duckdb
from datetime import date, timedelta
from unittest.mock import patch

from orchestration.sensors.anomaly_sensor import _check_revenue_anomaly


# ── Helpers ───────────────────────────────────────────────────────────────────

def _make_db(rows: list[dict]) -> str:
    """
    Create a temp DuckDB file seeded with mart_daily_revenue rows.
    Each row: {date, gross_revenue_usd, revenue_7d_avg_usd}
    Returns the file path (pytest tmp_path not available here so we use :memory: trick via fixture).
    """
    raise NotImplementedError("use _seed_conn directly")


def _seed_conn(conn: duckdb.DuckDBPyConnection, rows: list[dict]) -> None:
    """Populate gold.mart_daily_revenue in an existing connection."""
    conn.execute("CREATE SCHEMA IF NOT EXISTS gold")
    conn.execute("""
        CREATE OR REPLACE TABLE gold.mart_daily_revenue (
            date                DATE,
            total_orders        INTEGER,
            unique_customers    INTEGER,
            gross_revenue_usd   DOUBLE,
            avg_order_value_usd DOUBLE,
            revenue_7d_avg_usd  DOUBLE,
            revenue_wow_delta_usd DOUBLE,
            avg_fulfillment_days  DOUBLE,
            completed_orders    INTEGER,
            shipped_orders      INTEGER,
            gift_orders         INTEGER
        )
    """)
    for r in rows:
        conn.execute(
            "INSERT INTO gold.mart_daily_revenue (date, gross_revenue_usd, revenue_7d_avg_usd) VALUES (?, ?, ?)",
            [r["date"], r["gross_revenue_usd"], r["revenue_7d_avg_usd"]],
        )


@pytest.fixture
def db_path(tmp_path):
    """Return a path string for a fresh temp DuckDB file."""
    return str(tmp_path / "test.duckdb")


def _build_db(db_path: str, rows: list[dict]) -> str:
    conn = duckdb.connect(db_path)
    _seed_conn(conn, rows)
    conn.close()
    return db_path


TODAY = date.today()
YESTERDAY = TODAY - timedelta(days=1)
TWO_DAYS_AGO = TODAY - timedelta(days=2)


# ── Normal revenue — no anomaly ───────────────────────────────────────────────

class TestNoAnomaly:
    def test_revenue_matches_average(self, db_path):
        """Exactly equal revenue and average → no anomaly."""
        _build_db(db_path, [
            {"date": YESTERDAY, "gross_revenue_usd": 5000.0, "revenue_7d_avg_usd": 5000.0},
        ])
        assert _check_revenue_anomaly(db_path) is None

    def test_revenue_slightly_below_average(self, db_path):
        """29% drop is below the 30% threshold → no anomaly."""
        _build_db(db_path, [
            {"date": YESTERDAY, "gross_revenue_usd": 3550.0, "revenue_7d_avg_usd": 5000.0},
        ])
        assert _check_revenue_anomaly(db_path) is None

    def test_revenue_above_average(self, db_path):
        """Revenue spike above average → no anomaly."""
        _build_db(db_path, [
            {"date": YESTERDAY, "gross_revenue_usd": 9000.0, "revenue_7d_avg_usd": 5000.0},
        ])
        assert _check_revenue_anomaly(db_path) is None

    def test_exactly_at_threshold(self, db_path):
        """Exactly 30% drop is NOT strictly below threshold → no anomaly."""
        _build_db(db_path, [
            {"date": YESTERDAY, "gross_revenue_usd": 3500.0, "revenue_7d_avg_usd": 5000.0},
        ])
        assert _check_revenue_anomaly(db_path) is None


# ── Anomaly detected ──────────────────────────────────────────────────────────

class TestAnomalyDetected:
    def test_31_pct_drop_fires(self, db_path):
        """31% drop exceeds the 30% threshold → anomaly returned."""
        _build_db(db_path, [
            {"date": YESTERDAY, "gross_revenue_usd": 3450.0, "revenue_7d_avg_usd": 5000.0},
        ])
        result = _check_revenue_anomaly(db_path)
        assert result is not None
        assert result["today_revenue"] == 3450.0
        assert result["avg_7d_revenue"] == 5000.0
        assert result["drop_pct"] == 31.0
        assert result["threshold_pct"] == 30.0

    def test_severe_drop_fires(self, db_path):
        """90% drop — simulates a broken ingestion run."""
        _build_db(db_path, [
            {"date": YESTERDAY, "gross_revenue_usd": 500.0, "revenue_7d_avg_usd": 5000.0},
        ])
        result = _check_revenue_anomaly(db_path)
        assert result is not None
        assert result["drop_pct"] == 90.0

    def test_anomaly_dict_has_all_keys(self, db_path):
        """Returned dict has all expected keys."""
        _build_db(db_path, [
            {"date": YESTERDAY, "gross_revenue_usd": 1000.0, "revenue_7d_avg_usd": 5000.0},
        ])
        result = _check_revenue_anomaly(db_path)
        assert result is not None
        for key in ("report_date", "today_revenue", "avg_7d_revenue", "drop_pct", "threshold_pct"):
            assert key in result, f"Missing key: {key}"

    def test_most_recent_completed_day_is_used(self, db_path):
        """When multiple past days exist, only the latest completed day is evaluated."""
        _build_db(db_path, [
            {"date": TWO_DAYS_AGO, "gross_revenue_usd": 5000.0, "revenue_7d_avg_usd": 5000.0},
            {"date": YESTERDAY,    "gross_revenue_usd": 500.0,  "revenue_7d_avg_usd": 5000.0},
        ])
        result = _check_revenue_anomaly(db_path)
        assert result is not None
        assert result["today_revenue"] == 500.0  # yesterday was the worst, and most recent


# ── Partial-day guard ─────────────────────────────────────────────────────────

class TestPartialDayGuard:
    def test_today_is_excluded(self, db_path):
        """
        Today's data is always incomplete mid-day.
        Even if today's revenue looks like a 90% crash, the sensor
        must NOT fire — only completed days are checked.
        """
        _build_db(db_path, [
            {"date": TODAY,      "gross_revenue_usd": 100.0,  "revenue_7d_avg_usd": 5000.0},
            {"date": YESTERDAY,  "gross_revenue_usd": 5200.0, "revenue_7d_avg_usd": 5000.0},
        ])
        # Yesterday is fine, today's crash should be invisible
        assert _check_revenue_anomaly(db_path) is None

    def test_only_today_in_table_returns_none(self, db_path):
        """If the table has only today's (partial) row, nothing to evaluate → no alert."""
        _build_db(db_path, [
            {"date": TODAY, "gross_revenue_usd": 50.0, "revenue_7d_avg_usd": 5000.0},
        ])
        assert _check_revenue_anomaly(db_path) is None


# ── Edge cases ────────────────────────────────────────────────────────────────

class TestEdgeCases:
    def test_missing_file_returns_none(self, tmp_path):
        """Non-existent DuckDB path → returns None, no exception."""
        result = _check_revenue_anomaly(str(tmp_path / "does_not_exist.duckdb"))
        assert result is None

    def test_empty_table_returns_none(self, db_path):
        """Empty mart_daily_revenue → no rows to evaluate → None."""
        _build_db(db_path, [])
        assert _check_revenue_anomaly(db_path) is None

    def test_zero_7d_average_returns_none(self, db_path):
        """Zero 7d average (division by zero guard) → None."""
        _build_db(db_path, [
            {"date": YESTERDAY, "gross_revenue_usd": 0.0, "revenue_7d_avg_usd": 0.0},
        ])
        assert _check_revenue_anomaly(db_path) is None

    def test_custom_threshold_via_module_var(self, db_path):
        """
        Threshold is read from the module-level _DROP_THRESHOLD at call time.
        A 20% drop should not fire at 30% threshold but should fire at 10%.
        """
        import orchestration.sensors.anomaly_sensor as m

        _build_db(db_path, [
            {"date": YESTERDAY, "gross_revenue_usd": 4000.0, "revenue_7d_avg_usd": 5000.0},
        ])

        original = m._DROP_THRESHOLD
        try:
            m._DROP_THRESHOLD = 0.30
            assert _check_revenue_anomaly(db_path) is None  # 20% drop < 30% threshold

            m._DROP_THRESHOLD = 0.10
            result = _check_revenue_anomaly(db_path)
            assert result is not None                       # 20% drop > 10% threshold
            assert result["threshold_pct"] == 10.0
        finally:
            m._DROP_THRESHOLD = original
