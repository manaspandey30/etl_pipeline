-- Daily revenue summary — primary analytics mart
with orders as (
    select * from {{ ref('fct_orders') }}
    where not is_cancelled_or_refunded
),

daily as (
    select
        order_day                                   as date,
        order_year                                  as year,
        order_month_num                             as month,
        count(distinct order_id)                    as total_orders,
        count(distinct customer_id)                 as unique_customers,
        sum(total_amount_usd)                       as gross_revenue_usd,
        sum(subtotal_usd)                           as net_revenue_usd,
        sum(tax_amount_usd)                         as tax_collected_usd,
        sum(shipping_cost_usd)                      as shipping_revenue_usd,
        sum(item_count)                             as total_items_sold,
        avg(total_amount_usd)                       as avg_order_value_usd,
        count(*) filter (where is_gift)             as gift_orders,
        count(*) filter (where is_completed)        as completed_orders,
        count(*) filter (where has_shipped)         as shipped_orders,
        avg(fulfillment_days) filter (
            where fulfillment_days is not null
        )                                           as avg_fulfillment_days
    from orders
    group by 1, 2, 3
)

select
    *,
    -- 7-day rolling average revenue
    avg(gross_revenue_usd) over (
        order by date rows between 6 preceding and current row
    )                                               as revenue_7d_avg_usd,

    -- Month-over-month growth (requires sufficient data)
    gross_revenue_usd - lag(gross_revenue_usd, 7) over (
        order by date
    )                                               as revenue_wow_delta_usd

from daily
order by date
