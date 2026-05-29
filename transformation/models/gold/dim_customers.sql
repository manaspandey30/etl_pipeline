-- Customer dimension enriched with country metadata
with customers as (
    select * from {{ ref('stg_customers') }}
),

countries as (
    select * from {{ ref('stg_countries') }}
),

enriched as (
    select
        c.customer_id,
        c.email,
        c.first_name,
        c.last_name,
        c.full_name,
        c.gender,
        c.date_of_birth,
        c.age,
        c.age_cohort,
        c.country_code,
        c.country,
        c.city,
        c.state_province,
        c.registered_at,
        c.is_email_valid,
        c.is_age_valid,

        -- Country enrichment
        co.region,
        co.subregion,
        co.region_code,
        co.primary_currency_code         as country_currency,
        co.primary_language              as country_language,

        current_timestamp                as dbt_loaded_at
    from customers c
    left join countries co
        on upper(c.country_code) = upper(co.country_code_2)
    where c.is_email_valid
      and c.is_age_valid
)

select * from enriched
