select
    customer_id,
    full_name,
    country,
    region,
    age_cohort,
    gender,
    rfm_segment,
    total_orders,
    round(lifetime_value_usd, 2)    as lifetime_value_usd,
    round(avg_order_value_usd, 2)   as avg_order_value_usd,
    days_since_last_order,
    recency_score,
    frequency_score,
    monetary_score
from gold.mart_customer_lifetime_value
where rfm_segment != 'no_orders'
order by lifetime_value_usd desc
