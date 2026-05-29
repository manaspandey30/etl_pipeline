{{
    config(
        materialized='incremental',
        unique_key='order_id',
        on_schema_change='sync_all_columns'
    )
}}

-- Order fact table with currency normalization to USD
with orders as (
    select * from {{ ref('stg_orders') }}
    where is_order_date_valid
      and is_amount_valid
    {% if is_incremental() %}
      and order_date >= (
          select max(order_date) - interval '3 days' from {{ this }}
      )
    {% endif %}
),

rates as (
    select
        target_currency,
        rate,
        inverse_rate
    from {{ ref('stg_exchange_rates') }}
    where base_currency = 'EUR'  -- API base; we invert to get USD rates
),

-- Build a EUR→X lookup, then compute USD amounts
usd_rates as (
    -- Get EUR/USD rate to convert EUR→USD
    select rate as eur_to_usd from rates where target_currency = 'USD'
),

orders_usd as (
    select
        o.*,

        -- Normalize to USD: order_currency → EUR → USD
        coalesce(r.inverse_rate, 1.0) * ur.eur_to_usd     as fx_to_usd,
        round(o.total_amount * coalesce(r.inverse_rate, 1.0) * ur.eur_to_usd, 2) as total_amount_usd,
        round(o.subtotal    * coalesce(r.inverse_rate, 1.0) * ur.eur_to_usd, 2) as subtotal_usd,
        round(o.tax_amount  * coalesce(r.inverse_rate, 1.0) * ur.eur_to_usd, 2) as tax_amount_usd,
        round(o.shipping_cost * coalesce(r.inverse_rate, 1.0) * ur.eur_to_usd, 2) as shipping_cost_usd

    from orders o
    cross join usd_rates ur
    left join rates r on upper(o.currency) = upper(r.target_currency)
)

select
    order_id,
    customer_id,
    order_date,
    date_trunc('day',  order_date)   as order_day,
    date_trunc('week', order_date)   as order_week,
    date_trunc('month', order_date)  as order_month,
    date_part('year', order_date)    as order_year,
    date_part('month', order_date)   as order_month_num,
    date_part('dow', order_date)     as order_day_of_week,

    status,
    payment_method,
    shipping_method,
    currency,
    item_count,
    shipping_country_code,
    is_gift,
    is_cancelled_or_refunded,
    is_completed,
    has_shipped,
    fulfillment_days,
    shipped_at,
    delivered_at,

    -- Original amounts
    subtotal,
    tax_amount,
    shipping_cost,
    total_amount,

    -- USD-normalized amounts
    fx_to_usd,
    subtotal_usd,
    tax_amount_usd,
    shipping_cost_usd,
    total_amount_usd,

    current_timestamp                as dbt_loaded_at
from orders_usd
