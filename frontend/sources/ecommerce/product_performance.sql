select
    product_id,
    product_name,
    category,
    price_tier,
    popularity_tier,
    list_price_usd,
    rating_score,
    rating_count,
    orders_containing_product,
    unique_buyers,
    total_units_sold,
    round(total_revenue_usd, 2)     as total_revenue_usd,
    round(gross_revenue_usd, 2)     as gross_revenue_usd,
    round(total_discounts_usd, 2)   as total_discounts_usd,
    round(avg_selling_price, 2)     as avg_selling_price,
    round(avg_discount_pct, 1)      as avg_discount_pct,
    revenue_rank_in_category
from gold.mart_product_performance
order by total_revenue_usd desc nulls last
