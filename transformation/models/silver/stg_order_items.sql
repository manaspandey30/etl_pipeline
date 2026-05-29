{{
    config(
        materialized='incremental',
        unique_key='order_item_id',
        on_schema_change='sync_all_columns'
    )
}}

-- depends_on: {{ ref('stg_orders') }}

-- Cleaned order line items
with source as (
    select * from {{ source('bronze', 'raw_order_items') }}
    {% if is_incremental() %}
    where order_id not in (select order_id from {{ this }})
    {% endif %}
)

select
    order_item_id,
    order_id,
    cast(product_id as integer)             as product_id,
    cast(quantity as integer)               as quantity,
    cast(unit_price as decimal(10, 2))      as unit_price,
    cast(discount_pct as decimal(5, 2))     as discount_pct,
    cast(discount_amount as decimal(10, 2)) as discount_amount,
    cast(line_total as decimal(10, 2))      as line_total,

    -- Derived
    cast(quantity as integer) * cast(unit_price as decimal(10,2)) as gross_line_total,
    discount_pct > 0                                              as has_discount,

    current_timestamp                                             as dbt_loaded_at
from source
where order_item_id is not null
  and order_id is not null
