select
    payment_method,
    count(*)                            as orders,
    round(sum(total_amount_usd), 2)     as revenue_usd,
    round(avg(total_amount_usd), 2)     as avg_order_usd
from gold.fct_orders
where not is_cancelled_or_refunded
group by payment_method
order by orders desc
