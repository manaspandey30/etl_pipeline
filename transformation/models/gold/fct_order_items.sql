{{
    config(
        materialized='incremental',
        unique_key='order_item_id',
        on_schema_change='sync_all_columns'
    )
}}

-- Order items fact joined to products and orders
with items as (
    select * from {{ ref('stg_order_items') }}
),

orders as (
    select order_id, customer_id, order_date, status, currency, fx_to_usd, is_cancelled_or_refunded
    from {{ ref('fct_orders') }}
    {% if is_incremental() %}
    where order_date >= (
        select max(order_date) - interval '3 days' from {{ this }}
    )
    {% endif %}
),

products as (
    select product_id, product_name, category, price_tier, popularity_tier
    from {{ ref('dim_products') }}
)

select
    i.order_item_id,
    i.order_id,
    o.customer_id,
    i.product_id,
    o.order_date,
    o.status,
    o.currency,
    o.is_cancelled_or_refunded,

    -- Item details
    i.quantity,
    i.unit_price,
    i.discount_pct,
    i.discount_amount,
    i.line_total,
    i.gross_line_total,
    i.has_discount,

    -- USD-normalized
    round(i.line_total      * coalesce(o.fx_to_usd, 1.0), 2) as line_total_usd,
    round(i.gross_line_total * coalesce(o.fx_to_usd, 1.0), 2) as gross_line_total_usd,

    -- Product enrichment
    p.product_name,
    p.category,
    p.price_tier,
    p.popularity_tier,

    current_timestamp                                          as dbt_loaded_at
from items i
left join orders  o on i.order_id   = o.order_id
left join products p on i.product_id = p.product_id
