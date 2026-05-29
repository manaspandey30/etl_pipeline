-- Cleaned exchange rates with USD normalization
with source as (
    select * from {{ source('bronze', 'raw_exchange_rates') }}
)

select
    upper(trim(base_currency))          as base_currency,
    upper(trim(target_currency))        as target_currency,
    cast(rate as decimal(18, 8))        as rate,
    try_cast(rate_date as date)         as rate_date,
    cast(is_usd_base as boolean)        as is_usd_base,

    -- Inverse rate (to convert target → base)
    case when cast(rate as decimal(18,8)) > 0
        then 1.0 / cast(rate as decimal(18,8))
    end                                 as inverse_rate,

    current_timestamp                   as dbt_loaded_at
from source
where base_currency is not null
  and target_currency is not null
  and rate is not null
  and cast(rate as decimal(18,8)) > 0
