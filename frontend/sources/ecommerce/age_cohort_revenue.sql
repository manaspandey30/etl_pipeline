select
    age_cohort,
    count(*)                                as customers,
    round(avg(lifetime_value_usd), 2)       as avg_ltv,
    round(sum(lifetime_value_usd), 2)       as total_ltv,
    round(avg(total_orders), 1)             as avg_orders
from gold.mart_customer_lifetime_value
where age_cohort is not null
group by age_cohort
order by avg_ltv desc
