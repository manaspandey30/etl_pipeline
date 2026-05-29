"""
Post-run anomaly sensor.

Fires after every successful full_etl_pipeline run.
Checks whether today's gross revenue has dropped more than 30% below
the 7-day rolling average — a signal that something broke in ingestion
or the upstream APIs returned bad data.

Raises a RunFailureSensorContext alert (visible in Dagster UI) and logs
a structured warning that can be forwarded to any log sink.
"""

import os
from pathlib import Path

import duckdb
import structlog
from dagster import (
    RunStatusSensorContext,
    run_status_sensor,
    DagsterRunStatus,
)

logger = structlog.get_logger(__name__)

_DUCKDB_PATH = os.getenv("DUCKDB_PATH", "data/ecommerce.duckdb")
_DROP_THRESHOLD = float(os.getenv("REVENUE_ANOMALY_THRESHOLD", "0.30"))  # 30%


def _check_revenue_anomaly(duckdb_path: str) -> dict | None:
    """
    Query the latest day's revenue vs the 7-day rolling average.
    Returns a dict with anomaly details if a drop is detected, else None.
    """
    if not Path(duckdb_path).exists():
        return None

    conn = duckdb.connect(duckdb_path, read_only=True)
    try:
        row = conn.execute("""
            with latest as (
                -- Use the most recent *completed* day (exclude today to avoid partial-day false alerts)
                select
                    date,
                    gross_revenue_usd,
                    revenue_7d_avg_usd
                from gold.mart_daily_revenue
                where date < current_date
                order by date desc
                limit 1
            )
            select
                date::varchar                                        as report_date,
                round(gross_revenue_usd, 2)                         as today_revenue,
                round(revenue_7d_avg_usd, 2)                        as avg_7d_revenue,
                round(
                    (revenue_7d_avg_usd - gross_revenue_usd)
                    / nullif(revenue_7d_avg_usd, 0) * 100, 1
                )                                                   as drop_pct
            from latest
            where revenue_7d_avg_usd > 0
              and gross_revenue_usd < revenue_7d_avg_usd * (1 - {threshold})
        """.format(threshold=_DROP_THRESHOLD)).fetchone()
    finally:
        conn.close()

    if row is None:
        return None

    return {
        "report_date":   row[0],
        "today_revenue": row[1],
        "avg_7d_revenue": row[2],
        "drop_pct":       row[3],
        "threshold_pct":  _DROP_THRESHOLD * 100,
    }


@run_status_sensor(
    run_status=DagsterRunStatus.SUCCESS,
    name="revenue_anomaly_sensor",
    description="Alerts when latest-day revenue drops >30% below 7-day rolling average.",
    minimum_interval_seconds=60,
)
def revenue_anomaly_sensor(context: RunStatusSensorContext):
    anomaly = _check_revenue_anomaly(_DUCKDB_PATH)

    if anomaly is None:
        context.log.info("revenue_anomaly_sensor: no anomaly detected")
        return

    msg = (
        f"REVENUE ANOMALY DETECTED on {anomaly['report_date']}: "
        f"today=${anomaly['today_revenue']:,.0f} "
        f"vs 7d-avg=${anomaly['avg_7d_revenue']:,.0f} "
        f"(down {anomaly['drop_pct']}%, threshold={anomaly['threshold_pct']:.0f}%)"
    )

    logger.warning(
        "revenue.anomaly",
        report_date=anomaly["report_date"],
        today_revenue=anomaly["today_revenue"],
        avg_7d_revenue=anomaly["avg_7d_revenue"],
        drop_pct=anomaly["drop_pct"],
        threshold_pct=anomaly["threshold_pct"],
    )

    # Surface the alert in the Dagster UI as a sensor error
    raise Exception(msg)
