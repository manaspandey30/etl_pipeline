select
    date,
    round(forecasted_revenue_usd, 2)    as forecasted_revenue_usd,
    round(lower_bound_usd, 2)           as lower_bound_usd,
    round(upper_bound_usd, 2)           as upper_bound_usd,
    model,
    generated_at
from gold.fct_revenue_forecast
order by date
