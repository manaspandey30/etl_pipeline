---
title: Customer Analytics
---

```sql rfm_segments
select * from ecommerce.rfm_segments
```

```sql customers_by_region
select * from ecommerce.customers_by_region
```

```sql age_cohort
select * from ecommerce.age_cohort_revenue
```

```sql segment_options
select distinct rfm_segment as value, rfm_segment as label
from ecommerce.customer_ltv
order by rfm_segment
```

```sql region_options
select distinct region as value, region as label
from ecommerce.customer_ltv
where region is not null
order by region
```

# Customer Analytics

<LastRefreshed prefix="Data last updated"/>

## RFM Segmentation

> **RFM** measures each customer on three axes — **R**ecency (how recently they ordered), **F**requency (how often), and **M**onetary (how much they spend). Scores are combined to assign a business segment.

<Grid cols=2>

<BarChart
  data={rfm_segments}
  x=rfm_segment
  y=customers
  title="Customers per Segment"
  colorPalette={["#3b82f6", "#6366f1", "#8b5cf6", "#10b981", "#f59e0b", "#ef4444", "#6b7280"]}
/>

<BarChart
  data={rfm_segments}
  x=rfm_segment
  y=avg_ltv
  yFmt=usd0
  title="Avg Lifetime Value per Segment"
  colorPalette={["#f59e0b"]}
/>

</Grid>

<DataTable
  data={rfm_segments}
  rows=8
  fmt_avg_ltv=usd2
  fmt_total_ltv=usd0
/>

---

## Lifetime Value by Region

<BarChart
  data={customers_by_region}
  x=region
  y=total_ltv
  yFmt=usd0
  title="Total LTV by World Region"
  swapXY=true
  colorPalette={["#6366f1"]}
/>

---

## Revenue by Age Cohort

<BarChart
  data={age_cohort}
  x=age_cohort
  y=avg_ltv
  yFmt=usd0
  title="Average LTV by Age Group"
  colorPalette={["#10b981"]}
/>

<DataTable
  data={age_cohort}
  rows=5
  fmt_avg_ltv=usd2
  fmt_total_ltv=usd0
/>

---

## Top Customers by Lifetime Value

<Grid cols=2>

<Dropdown
  name=segment_filter
  data={segment_options}
  value=value
  label=label
  title="Filter by RFM Segment"
/>

<Dropdown
  name=region_filter
  data={region_options}
  value=value
  label=label
  title="Filter by Region"
/>

</Grid>

```sql filtered_customers
select *
from ecommerce.customer_ltv
where 1=1
  ${inputs.segment_filter.value ? "and rfm_segment = '" + inputs.segment_filter.value + "'" : ""}
  ${inputs.region_filter.value ? "and region = '" + inputs.region_filter.value + "'" : ""}
order by lifetime_value_usd desc
```

<DataTable
  data={filtered_customers}
  rows=15
  search=true
  fmt_lifetime_value_usd=usd2
  fmt_avg_order_value_usd=usd2
/>
