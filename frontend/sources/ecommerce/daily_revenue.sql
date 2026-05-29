select
    date,
    total_orders,
    unique_customers,
    round(gross_revenue_usd, 2)     as gross_revenue_usd,
    round(avg_order_value_usd, 2)   as avg_order_value_usd,
    round(revenue_7d_avg_usd, 2)    as revenue_7d_avg_usd,
    round(revenue_wow_delta_usd, 2) as revenue_wow_delta_usd,
    avg_fulfillment_days,
    completed_orders,
    shipped_orders,
    gift_orders
from gold.mart_daily_revenue
order by date
