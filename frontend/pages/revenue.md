---
title: Revenue Analytics
---

```sql payment_methods
select * from ecommerce.payment_methods
```

```sql forecast
select * from ecommerce.revenue_forecast
```

```sql last_30_days
select date, gross_revenue_usd
from ecommerce.daily_revenue
order by date desc
limit 30
```

# Revenue Analytics

<LastRefreshed prefix="Data last updated"/>

<DateRange
  name=date_range
  start=2024-01-01
  defaultValue="Last 90 Days"
/>

```sql daily_revenue
select *
from ecommerce.daily_revenue
where date >= '${inputs.date_range.start}'
  and date <= '${inputs.date_range.end}'
order by date
```

```sql monthly_revenue
select
    date_trunc('month', date)           as month,
    sum(total_orders)                   as orders,
    sum(unique_customers)               as customers,
    round(sum(gross_revenue_usd), 2)    as gross_revenue_usd,
    round(avg(avg_order_value_usd), 2)  as avg_order_value_usd,
    round(avg(avg_fulfillment_days), 1) as avg_fulfillment_days
from ecommerce.daily_revenue
where date >= '${inputs.date_range.start}'
  and date <= '${inputs.date_range.end}'
group by 1
order by 1
```

## Daily Revenue

<LineChart
  data={daily_revenue}
  x=date
  y={["gross_revenue_usd", "revenue_7d_avg_usd"]}
  yFmt=usd0
  seriesNames={["Daily Revenue", "7-Day Avg"]}
  seriesColors={["#3b82f6", "#f59e0b"]}
  area=true
/>

---

## Month-over-Month

<BarChart
  data={monthly_revenue}
  x=month
  y=gross_revenue_usd
  yFmt=usd0
  title="Monthly Gross Revenue"
  colorPalette={["#3b82f6"]}
/>

<DataTable
  data={monthly_revenue}
  rows=12
  fmt_gross_revenue_usd=usd0
  fmt_avg_order_value_usd=usd2
/>

---

## Avg Order Value Trend

<LineChart
  data={daily_revenue}
  x=date
  y=avg_order_value_usd
  yFmt=usd0
  title="Average Order Value — Daily"
  seriesColors={["#6366f1"]}
/>

---

## Fulfillment Performance

<LineChart
  data={daily_revenue}
  x=date
  y=avg_fulfillment_days
  title="Avg Fulfillment Days"
  seriesColors={["#10b981"]}
/>

---

## Payment Methods

<Grid cols=2>

<ECharts config={
  {
    tooltip: { trigger: 'item', formatter: '{b}: {c} orders ({d}%)' },
    legend: { orient: 'vertical', right: 10, top: 'center' },
    series: [{
      type: 'pie',
      radius: ['45%', '72%'],
      center: ['40%', '50%'],
      data: payment_methods.map(d => ({ name: d.payment_method, value: d.orders })),
      label: { show: false },
      emphasis: { label: { show: true, fontSize: 16, fontWeight: 'bold' } }
    }]
  }
}/>

<DataTable
  data={payment_methods}
  rows=6
  fmt_revenue_usd=usd0
  fmt_avg_order_usd=usd2
/>

</Grid>

---

## 14-Day Revenue Forecast

> Forecast generated using **Holt-Winters Exponential Smoothing** on the last 90 days of daily revenue. The shaded band shows the ±1.5σ confidence interval.

```sql forecast_combined
select
    date,
    null                        as actual_revenue_usd,
    forecasted_revenue_usd,
    lower_bound_usd,
    upper_bound_usd
from ecommerce.revenue_forecast

union all

select
    date,
    gross_revenue_usd           as actual_revenue_usd,
    null                        as forecasted_revenue_usd,
    null                        as lower_bound_usd,
    null                        as upper_bound_usd
from ecommerce.daily_revenue
order by date
```

<LineChart
  data={forecast_combined}
  x=date
  y={["actual_revenue_usd", "forecasted_revenue_usd"]}
  yFmt=usd0
  title="Actual Revenue vs 14-Day Forecast"
  seriesNames={["Actual", "Forecast"]}
  seriesColors={["#3b82f6", "#f59e0b"]}
/>

<Grid cols=2>

<LineChart
  data={forecast}
  x=date
  y={["lower_bound_usd", "forecasted_revenue_usd", "upper_bound_usd"]}
  yFmt=usd0
  title="Forecast with Confidence Interval"
  seriesNames={["Lower bound", "Point forecast", "Upper bound"]}
  seriesColors={["#94a3b8", "#f59e0b", "#94a3b8"]}
/>

<DataTable
  data={forecast}
  rows=14
  fmt_forecasted_revenue_usd=usd0
  fmt_lower_bound_usd=usd0
  fmt_upper_bound_usd=usd0
/>

</Grid>
