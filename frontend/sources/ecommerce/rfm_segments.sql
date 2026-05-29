select
    rfm_segment,
    count(*)                                as customers,
    round(avg(lifetime_value_usd), 2)       as avg_ltv,
    round(sum(lifetime_value_usd), 2)       as total_ltv,
    round(avg(total_orders), 1)             as avg_orders,
    round(avg(days_since_last_order), 0)    as avg_days_since_order
from gold.mart_customer_lifetime_value
group by rfm_segment
order by total_ltv desc
