-- Cleaned and typed product catalog
with source as (
    select * from {{ source('bronze', 'raw_products') }}
),

cleaned as (
    select
        cast(id as integer)             as product_id,
        trim(title)                     as product_name,
        cast(price as decimal(10, 2))   as price_usd,
        trim(lower(category))           as category,
        category_slug,
        trim(description)               as description,
        "rating.rate"::decimal(3, 1)    as rating_score,
        "rating.count"::integer         as rating_count,

        -- Data quality flags
        price > 0                                               as is_price_valid,
        length(trim(title)) > 2                                 as is_title_valid,
        "rating.rate"::decimal(3, 1) between 0 and 5           as is_rating_valid,

        current_timestamp                               as dbt_loaded_at
    from source
    where id is not null
)

select * from cleaned
