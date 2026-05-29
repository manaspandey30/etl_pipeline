-- Customer lifetime value and RFM segmentation
with orders as (
    select * from {{ ref('fct_orders') }}
    where not is_cancelled_or_refunded
),

customers as (
    select * from {{ ref('dim_customers') }}
),

order_agg as (
    select
        customer_id,
        count(distinct order_id)                    as total_orders,
        sum(total_amount_usd)                       as lifetime_value_usd,
        avg(total_amount_usd)                       as avg_order_value_usd,
        min(order_date)                             as first_order_date,
        max(order_date)                             as last_order_date,
        sum(item_count)                             as total_items_purchased,
        count(*) filter (where is_gift)             as gift_orders,
        -- Days since last order (recency)
        datediff('day', max(order_date), current_timestamp) as days_since_last_order
    from orders
    group by 1
),

rfm as (
    select
        *,
        -- RFM scoring (1=worst, 5=best)
        ntile(5) over (order by days_since_last_order desc)  as recency_score,
        ntile(5) over (order by total_orders asc)            as frequency_score,
        ntile(5) over (order by lifetime_value_usd asc)      as monetary_score
    from order_agg
),

segmented as (
    select
        *,
        recency_score + frequency_score + monetary_score as rfm_total,
        case
            when recency_score >= 4 and frequency_score >= 4 and monetary_score >= 4 then 'champions'
            when recency_score >= 3 and frequency_score >= 3                          then 'loyal'
            when recency_score >= 4 and frequency_score <= 2                          then 'new_customers'
            when recency_score <= 2 and frequency_score >= 3                          then 'at_risk'
            when recency_score <= 2 and frequency_score <= 2                          then 'lost'
            else 'potential_loyalist'
        end                                                  as rfm_segment
    from rfm
)

select
    c.customer_id,
    c.full_name,
    c.email,
    c.age_cohort,
    c.gender,
    c.country,
    c.region,
    c.region_code,
    c.registered_at,

    -- LTV metrics
    coalesce(s.total_orders, 0)             as total_orders,
    coalesce(s.lifetime_value_usd, 0)       as lifetime_value_usd,
    coalesce(s.avg_order_value_usd, 0)      as avg_order_value_usd,
    s.first_order_date,
    s.last_order_date,
    coalesce(s.total_items_purchased, 0)    as total_items_purchased,
    coalesce(s.gift_orders, 0)              as gift_orders,
    s.days_since_last_order,

    -- RFM
    coalesce(s.recency_score, 1)            as recency_score,
    coalesce(s.frequency_score, 1)          as frequency_score,
    coalesce(s.monetary_score, 1)           as monetary_score,
    coalesce(s.rfm_segment, 'no_orders')    as rfm_segment,

    current_timestamp                       as dbt_loaded_at
from customers c
left join segmented s using (customer_id)
