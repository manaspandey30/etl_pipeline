---
title: Product Performance
---

```sql by_category
select * from ecommerce.revenue_by_category
```

```sql by_price_tier
select
    price_tier,
    count(*)                            as products,
    sum(total_units_sold)               as total_units,
    round(sum(total_revenue_usd), 2)    as total_revenue_usd,
    round(avg(avg_discount_pct), 1)     as avg_discount_pct
from ecommerce.product_performance
group by price_tier
order by total_revenue_usd desc nulls last
```

```sql category_options
select distinct category as value, category as label
from ecommerce.product_performance
order by category
```

```sql price_tier_options
select distinct price_tier as value, price_tier as label
from ecommerce.product_performance
order by price_tier
```

# Product Performance

<LastRefreshed prefix="Data last updated"/>

## Revenue by Category

<BarChart
  data={by_category}
  x=category
  y=total_revenue_usd
  yFmt=usd0
  title="Total Revenue by Category"
  swapXY=true
  colorPalette={["#3b82f6", "#6366f1", "#8b5cf6", "#a78bfa"]}
/>

---

## Revenue by Price Tier

<Grid cols=2>

<ECharts config={
  {
    tooltip: { trigger: 'item', formatter: '{b}: ${c} ({d}%)' },
    legend: { bottom: 0 },
    series: [{
      type: 'pie',
      radius: ['40%', '68%'],
      data: by_price_tier.map(d => ({ name: d.price_tier, value: d.total_revenue_usd })),
      label: { formatter: '{b}\n{d}%' }
    }]
  }
}/>

<DataTable
  data={by_price_tier}
  rows=5
  fmt_total_revenue_usd=usd0
/>

</Grid>

---

## Units Sold vs Revenue

<Grid cols=2>

<Dropdown
  name=category_filter
  data={category_options}
  value=value
  label=label
  title="Filter by Category"
/>

<Dropdown
  name=tier_filter
  data={price_tier_options}
  value=value
  label=label
  title="Filter by Price Tier"
/>

</Grid>

```sql products
select *
from ecommerce.product_performance
where 1=1
  ${inputs.category_filter.value ? "and category = '" + inputs.category_filter.value + "'" : ""}
  ${inputs.tier_filter.value ? "and price_tier = '" + inputs.tier_filter.value + "'" : ""}
order by total_revenue_usd desc nulls last
```

<ScatterPlot
  data={products}
  x=total_units_sold
  y=total_revenue_usd
  yFmt=usd0
  series=category
  pointSize=rating_score
  title="Units Sold vs Revenue (point size = rating)"
/>

---

## All Products

<DataTable
  data={products}
  rows=20
  search=true
  fmt_total_revenue_usd=usd0
  fmt_avg_selling_price=usd2
  fmt_list_price_usd=usd2
  fmt_total_discounts_usd=usd0
/>
