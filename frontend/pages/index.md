---
title: E-Commerce Analytics
---

```sql kpis
select * from ecommerce.kpis
```

```sql order_status
select * from ecommerce.order_status
```

```sql rfm_segments
select * from ecommerce.rfm_segments
```

# E-Commerce Analytics

<LastRefreshed prefix="Data last updated"/>

<DateRange
  name=date_range
  start=2024-01-01
  defaultValue="Last 90 Days"
/>

```sql filtered_revenue
select
    date,
    gross_revenue_usd,
    revenue_7d_avg_usd
from ecommerce.daily_revenue
where date >= '${inputs.date_range.start}'
  and date <= '${inputs.date_range.end}'
order by date
```

```sql filtered_category
select
    category,
    round(sum(line_total_usd), 2) as total_revenue_usd
from ecommerce.order_items_daily
where order_date >= '${inputs.date_range.start}'
  and order_date <= '${inputs.date_range.end}'
group by category
order by total_revenue_usd desc
```

```sql filtered_kpis
select
    round(sum(gross_revenue_usd), 2)                                       as total_revenue_usd,
    count(distinct date)                                                    as days_of_data,
    round(sum(gross_revenue_usd) / nullif(count(distinct date), 0), 2)    as revenue_per_day,
    round(avg(avg_order_value_usd), 2)                                     as avg_order_value_usd,
    sum(total_orders)                                                       as total_orders
from ecommerce.daily_revenue
where date >= '${inputs.date_range.start}'
  and date <= '${inputs.date_range.end}'
```

<Grid cols=4>

<BigValue
  data={filtered_kpis}
  value=total_revenue_usd
  title="Gross Revenue"
  fmt=usd2
  comparison=revenue_per_day
  comparisonTitle="avg / day"
  comparisonFmt=usd0
/>

<BigValue
  data={filtered_kpis}
  value=total_orders
  title="Total Orders"
  fmt=num0
/>

<BigValue
  data={filtered_kpis}
  value=avg_order_value_usd
  title="Avg Order Value"
  fmt=usd2
/>

<BigValue
  data={filtered_kpis}
  value=days_of_data
  title="Days of Data"
  fmt=num0
/>

</Grid>

---

## Revenue Trend

<LineChart
  data={filtered_revenue}
  x=date
  y={["gross_revenue_usd", "revenue_7d_avg_usd"]}
  yFmt=usd0
  title="Daily Revenue vs 7-Day Rolling Average"
  seriesNames={["Daily Revenue", "7-Day Avg"]}
  seriesColors={["#3b82f6", "#f59e0b"]}
  area=true
/>

---

## Revenue by Category

<BarChart
  data={filtered_category}
  x=category
  y=total_revenue_usd
  yFmt=usd0
  title="Revenue by Product Category"
  swapXY=true
  colorPalette={["#3b82f6", "#6366f1", "#8b5cf6", "#a78bfa"]}
/>

---

## Order Status Breakdown

<Grid cols=2>

<ECharts config={
  {
    tooltip: { trigger: 'item', formatter: '{b}: {c} orders ({d}%)' },
    legend: { bottom: 0 },
    series: [{
      type: 'pie',
      radius: ['40%', '70%'],
      data: order_status.map(d => ({ name: d.status, value: d.orders })),
      label: { show: false },
      labelLine: { show: false },
      emphasis: { label: { show: true, fontSize: 14, fontWeight: 'bold', formatter: '{b}\n{d}%' } }
    }]
  }
}/>

<DataTable
  data={order_status}
  rows=6
/>

</Grid>

---

## Customer Segments (RFM)

<BarChart
  data={rfm_segments}
  x=rfm_segment
  y=customers
  title="Customers per RFM Segment"
  colorPalette={["#3b82f6"]}
/>
