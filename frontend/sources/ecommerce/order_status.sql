select
    status,
    count(*)                            as orders,
    round(sum(total_amount_usd), 2)     as revenue_usd,
    round(avg(total_amount_usd), 2)     as avg_order_usd,
    round(avg(fulfillment_days), 1)     as avg_fulfillment_days
from gold.fct_orders
group by status
order by orders desc
