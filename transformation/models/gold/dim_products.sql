-- Product dimension with pricing tiers
with products as (
    select * from {{ ref('stg_products') }}
)

select
    product_id,
    product_name,
    category,
    category_slug,
    description,
    price_usd,
    rating_score,
    rating_count,
    is_price_valid,
    is_rating_valid,

    -- Pricing tier
    case
        when price_usd < 20  then 'budget'
        when price_usd < 50  then 'mid_range'
        when price_usd < 150 then 'premium'
        else 'luxury'
    end                         as price_tier,

    -- Popularity tier based on rating count
    case
        when rating_count >= 400 then 'high'
        when rating_count >= 200 then 'medium'
        else 'low'
    end                         as popularity_tier,

    current_timestamp           as dbt_loaded_at
from products
where is_price_valid
  and is_title_valid
