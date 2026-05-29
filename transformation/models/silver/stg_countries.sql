-- Cleaned country reference data
with source as (
    select * from {{ source('bronze', 'raw_countries') }}
)

select
    upper(trim(country_code_2))         as country_code_2,
    upper(trim(country_code_3))         as country_code_3,
    trim(country_name)                  as country_name,
    trim(official_name)                 as official_name,
    trim(region)                        as region,
    trim(subregion)                     as subregion,
    upper(trim(primary_currency_code))  as primary_currency_code,
    trim(primary_currency_name)         as primary_currency_name,
    trim(primary_language)              as primary_language,
    cast(population as bigint)          as population,

    -- Derived
    case region
        when 'Americas' then 'AMER'
        when 'Europe'   then 'EMEA'
        when 'Africa'   then 'EMEA'
        when 'Asia'     then 'APAC'
        when 'Oceania'  then 'APAC'
        else 'OTHER'
    end                                 as region_code,

    current_timestamp                   as dbt_loaded_at
from source
where country_code_2 is not null
