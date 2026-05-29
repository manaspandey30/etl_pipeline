# Pipeline Monitoring Queries

Run these against `data/ecommerce.duckdb` to monitor pipeline health.

## Pipeline Health

```sql
-- Row counts per bronze table
SELECT 'products'      AS table_name, COUNT(*) AS rows FROM bronze.raw_products
UNION ALL
SELECT 'customers',     COUNT(*) FROM bronze.raw_customers
UNION ALL
SELECT 'orders',        COUNT(*) FROM bronze.raw_orders
UNION ALL
SELECT 'order_items',   COUNT(*) FROM bronze.raw_order_items
UNION ALL
SELECT 'exchange_rates',COUNT(*) FROM bronze.raw_exchange_rates
UNION ALL
SELECT 'countries',     COUNT(*) FROM bronze.raw_countries;
```

## Revenue Summary

```sql
SELECT
    order_month,
    COUNT(*)              AS orders,
    ROUND(SUM(total_amount_usd), 2) AS revenue_usd,
    ROUND(AVG(total_amount_usd), 2) AS aov_usd
FROM gold.fct_orders
WHERE NOT is_cancelled_or_refunded
GROUP BY 1
ORDER BY 1;
```

## RFM Segment Distribution

```sql
SELECT
    rfm_segment,
    COUNT(*)                             AS customers,
    ROUND(AVG(lifetime_value_usd), 2)   AS avg_ltv,
    ROUND(SUM(lifetime_value_usd), 2)   AS total_ltv
FROM gold.mart_customer_lifetime_value
GROUP BY 1
ORDER BY total_ltv DESC;
```

## Top Products by Revenue

```sql
SELECT product_name, category, total_revenue_usd, total_units_sold
FROM gold.mart_product_performance
ORDER BY total_revenue_usd DESC
LIMIT 10;
```
