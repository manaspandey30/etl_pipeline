"""
Revenue forecasting asset.

Reads gold.mart_daily_revenue, fits an Exponential Smoothing (Holt-Winters)
model on the last 90 days of daily revenue, and writes a 14-day forward
forecast back to gold.fct_revenue_forecast in DuckDB.

Runs after dbt completes so the mart table is always fresh.
"""

import os
from datetime import timedelta

import duckdb
import pandas as pd
import structlog
from dagster import asset, AssetExecutionContext, Output, MetadataValue
from statsmodels.tsa.holtwinters import ExponentialSmoothing

logger = structlog.get_logger(__name__)

_DUCKDB_PATH = os.getenv("DUCKDB_PATH", "data/ecommerce.duckdb")
_FORECAST_DAYS = int(os.getenv("FORECAST_DAYS", "14"))
_TRAINING_DAYS = int(os.getenv("FORECAST_TRAINING_DAYS", "90"))


def _run_forecast(duckdb_path: str, forecast_days: int, training_days: int) -> pd.DataFrame:
    """
    Fit Holt-Winters on recent daily revenue and return a forecast DataFrame.
    Columns: date, forecasted_revenue_usd, lower_bound_usd, upper_bound_usd, model, generated_at
    """
    conn = duckdb.connect(duckdb_path, read_only=True)
    try:
        df = conn.execute(f"""
            SELECT date::date AS date, gross_revenue_usd
            FROM gold.mart_daily_revenue
            WHERE date < current_date           -- exclude partial today
            ORDER BY date DESC
            LIMIT {training_days}
        """).df()
    finally:
        conn.close()

    if len(df) < 14:
        raise ValueError(f"Need at least 14 days of history, got {len(df)}")

    df = df.sort_values("date").set_index("date")
    series = df["gross_revenue_usd"]

    # Holt-Winters with additive trend, no seasonality
    # (daily e-commerce data rarely has clean weekly seasonality with <90 obs)
    model = ExponentialSmoothing(
        series,
        trend="add",
        seasonal=None,
        initialization_method="estimated",
    ).fit(optimized=True)

    last_date = series.index[-1]
    future_dates = [last_date + timedelta(days=i + 1) for i in range(forecast_days)]

    point_forecast = model.forecast(forecast_days)

    # Bootstrap a simple confidence interval: ±1.5 * in-sample residual std
    residual_std = (series - model.fittedvalues).std()
    margin = 1.5 * residual_std

    result = pd.DataFrame({
        "date":                  future_dates,
        "forecasted_revenue_usd": point_forecast.round(2).values,
        "lower_bound_usd":        (point_forecast - margin).clip(lower=0).round(2).values,
        "upper_bound_usd":        (point_forecast + margin).round(2).values,
        "model":                  "holt_winters_additive",
        "generated_at":           pd.Timestamp.utcnow(),
    })

    return result


@asset(
    group_name="gold",
    tags={"layer": "gold"},
    deps=["ecommerce_dbt_assets"],
    description="14-day revenue forecast using Holt-Winters Exponential Smoothing.",
)
def gold_revenue_forecast(context: AssetExecutionContext) -> Output[dict]:
    forecast_df = _run_forecast(_DUCKDB_PATH, _FORECAST_DAYS, _TRAINING_DAYS)

    conn = duckdb.connect(_DUCKDB_PATH)
    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS gold.fct_revenue_forecast (
                date                    DATE,
                forecasted_revenue_usd  DOUBLE,
                lower_bound_usd         DOUBLE,
                upper_bound_usd         DOUBLE,
                model                   VARCHAR,
                generated_at            TIMESTAMP
            )
        """)
        # Full replace on every run — forecast always regenerated fresh
        conn.execute("DELETE FROM gold.fct_revenue_forecast")
        conn.execute("INSERT INTO gold.fct_revenue_forecast SELECT * FROM forecast_df")
        rows = conn.execute("SELECT COUNT(*) FROM gold.fct_revenue_forecast").fetchone()[0]
    finally:
        conn.close()

    logger.info(
        "forecast.complete",
        rows=rows,
        forecast_start=str(forecast_df["date"].min()),
        forecast_end=str(forecast_df["date"].max()),
    )

    context.log.info(f"Forecast written: {rows} rows ({forecast_df['date'].min()} → {forecast_df['date'].max()})")

    return Output(
        {"rows": rows, "start": str(forecast_df["date"].min()), "end": str(forecast_df["date"].max())},
        metadata={
            "rows":           MetadataValue.int(rows),
            "forecast_start": MetadataValue.text(str(forecast_df["date"].min())),
            "forecast_end":   MetadataValue.text(str(forecast_df["date"].max())),
            "avg_forecast":   MetadataValue.float(round(forecast_df["forecasted_revenue_usd"].mean(), 2)),
        },
    )
