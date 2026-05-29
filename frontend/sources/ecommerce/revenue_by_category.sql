select
    category,
    count(distinct product_id)          as products,
    sum(total_units_sold)               as total_units,
    round(sum(total_revenue_usd), 2)    as total_revenue_usd,
    round(avg(avg_discount_pct), 1)     as avg_discount_pct
from gold.mart_product_performance
group by category
order by total_revenue_usd desc nulls last
