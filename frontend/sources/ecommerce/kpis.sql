select
    round(sum(gross_revenue_usd), 2)                                    as total_revenue_usd,
    sum(total_orders)                                                   as total_orders,
    round(avg(avg_order_value_usd), 2)                                  as avg_order_value_usd,
    round(sum(gross_revenue_usd) / nullif(count(distinct date), 0), 2) as revenue_per_day,
    count(distinct date)                                                as days_of_data
from gold.mart_daily_revenue
