select
    coalesce(region, 'Unknown')         as region,
    count(*)                            as customers,
    round(sum(lifetime_value_usd), 2)   as total_ltv,
    round(avg(lifetime_value_usd), 2)   as avg_ltv
from gold.mart_customer_lifetime_value
group by region
order by total_ltv desc
