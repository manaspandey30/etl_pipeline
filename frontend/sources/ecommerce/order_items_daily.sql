select
    order_date,
    category,
    round(sum(line_total_usd), 2)   as line_total_usd,
    sum(quantity)                   as quantity,
    count(distinct order_id)        as orders
from gold.fct_order_items
where not is_cancelled_or_refunded
group by 1, 2
order by 1, 2
