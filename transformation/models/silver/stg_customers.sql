-- Cleaned customer profiles with PII-safe transformations
with source as (
    select * from {{ source('bronze', 'raw_customers') }}
),

cleaned as (
    select
        customer_id,
        lower(trim(email))              as email,
        trim(first_name)                as first_name,
        trim(last_name)                 as last_name,
        first_name || ' ' || last_name  as full_name,
        lower(gender)                   as gender,
        try_cast(date_of_birth as timestamp) as date_of_birth,
        cast(age as integer)            as age,
        upper(country_code)             as country_code,
        trim(country)                   as country,
        trim(city)                      as city,
        trim(state)                     as state_province,
        try_cast(registered_at as timestamp) as registered_at,

        -- Derived segments
        case
            when age < 25 then 'gen_z'
            when age < 40 then 'millennial'
            when age < 55 then 'gen_x'
            else 'boomer_plus'
        end                             as age_cohort,

        -- Data quality flags
        email like '%@%'                as is_email_valid,
        age between 18 and 100          as is_age_valid,

        current_timestamp               as dbt_loaded_at
    from source
    where customer_id is not null
)

select * from cleaned
