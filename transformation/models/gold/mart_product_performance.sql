-- Product performance metrics across all completed orders
with items as (
    select * from {{ ref('fct_order_items') }}
    where not is_cancelled_or_refunded
),

products as (
    select * from {{ ref('dim_products') }}
)

select
    p.product_id,
    p.product_name,
    p.category,
    p.price_tier,
    p.popularity_tier,
    p.price_usd                             as list_price_usd,
    p.rating_score,
    p.rating_count,

    -- Sales metrics
    count(distinct i.order_id)              as orders_containing_product,
    count(distinct i.customer_id)           as unique_buyers,
    sum(i.quantity)                         as total_units_sold,
    sum(i.line_total_usd)                   as total_revenue_usd,
    sum(i.gross_line_total_usd)             as gross_revenue_usd,
    sum(i.discount_amount * coalesce(
        (select fx_to_usd from {{ ref('fct_orders') }} fo where fo.order_id = i.order_id limit 1), 1.0)
    )                                       as total_discounts_usd,
    avg(i.unit_price)                       as avg_selling_price,
    avg(i.discount_pct)                     as avg_discount_pct,
    count(*) filter (where i.has_discount)  as discounted_line_items,

    -- Revenue rank within category
    rank() over (
        partition by p.category
        order by sum(i.line_total_usd) desc
    )                                       as revenue_rank_in_category,

    current_timestamp                       as dbt_loaded_at
from products p
left join items i using (product_id)
group by 1, 2, 3, 4, 5, 6, 7, 8
