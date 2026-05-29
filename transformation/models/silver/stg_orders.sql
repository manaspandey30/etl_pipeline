{{
    config(
        materialized='incremental',
        unique_key='order_id',
        on_schema_change='sync_all_columns'
    )
}}

-- Cleaned and enriched order headers
with source as (
    select * from {{ source('bronze', 'raw_orders') }}
    {% if is_incremental() %}
    where try_cast(order_date as timestamp) >= (
        select max(order_date) - interval '3 days' from {{ this }}
    )
    {% endif %}
),

cleaned as (
    select
        order_id,
        customer_id,
        try_cast(order_date as timestamp)       as order_date,
        lower(trim(status))                     as status,
        lower(trim(payment_method))             as payment_method,
        lower(trim(shipping_method))            as shipping_method,
        cast(shipping_cost as decimal(10, 2))   as shipping_cost,
        upper(trim(currency))                   as currency,
        cast(subtotal as decimal(10, 2))        as subtotal,
        cast(tax_rate as decimal(5, 4))         as tax_rate,
        cast(tax_amount as decimal(10, 2))      as tax_amount,
        cast(total_amount as decimal(10, 2))    as total_amount,
        cast(item_count as integer)             as item_count,
        try_cast(shipped_at as timestamp)       as shipped_at,
        try_cast(delivered_at as timestamp)     as delivered_at,
        upper(trim(shipping_address_country))   as shipping_country_code,
        cast(is_gift as boolean)                as is_gift,
        notes,

        -- Derived flags
        status in ('cancelled', 'refunded')                     as is_cancelled_or_refunded,
        status = 'delivered'                                    as is_completed,
        shipped_at is not null                                  as has_shipped,
        try_cast(order_date as timestamp) is not null           as is_order_date_valid,
        cast(total_amount as decimal(10,2)) > 0                 as is_amount_valid,

        -- Fulfillment duration (days)
        case
            when delivered_at is not null and order_date is not null
            then datediff(
                'day',
                try_cast(order_date as timestamp),
                try_cast(delivered_at as timestamp)
            )
        end                                                     as fulfillment_days,

        current_timestamp                                       as dbt_loaded_at
    from source
    where order_id is not null
)

select * from cleaned
