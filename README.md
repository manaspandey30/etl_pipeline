# E-Commerce ETL Pipeline

A production-grade, end-to-end data engineering project that ingests data from multiple external APIs, transforms it through a medallion architecture, runs a revenue forecast, detects anomalies, and serves an interactive analytics dashboard.

**Stack:** Dagster · dbt · DuckDB · Evidence.dev · Stripe · Python 3.11

---

## Table of Contents

- [Architecture Overview](#architecture-overview)
- [Data Flow](#data-flow)
- [Project Structure](#project-structure)
- [Tech Stack](#tech-stack)
- [Data Sources](#data-sources)
- [Medallion Architecture](#medallion-architecture)
- [Orchestration](#orchestration)
- [Analytics Dashboard](#analytics-dashboard)
- [Revenue Forecasting](#revenue-forecasting)
- [Anomaly Detection](#anomaly-detection)
- [Stripe Sandbox Integration](#stripe-sandbox-integration)
- [Getting Started](#getting-started)
- [Running the Pipeline](#running-the-pipeline)
- [Testing](#testing)
- [Configuration](#configuration)
- [Docker Deployment](#docker-deployment)

---

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────────────┐
│                         External APIs                               │
│  FakeStore API · RandomUser · Frankfurter (ECB) · REST Countries    │
│                      Faker / Stripe Sandbox                         │
└────────────────────────────┬────────────────────────────────────────┘
                             │  httpx + tenacity (retry)
                             ▼
┌─────────────────────────────────────────────────────────────────────┐
│                    Bronze Layer  (raw JSON)                          │
│         data/bronze/<source>/YYYY-MM-DD.json                        │
│         Envelope: source · extracted_at · record_count · MD5        │
└────────────────────────────┬────────────────────────────────────────┘
                             │  BronzeLoader (pandas → DuckDB)
                             ▼
┌─────────────────────────────────────────────────────────────────────┐
│              DuckDB  ─  bronze.raw_*  tables                        │
└────────────────────────────┬────────────────────────────────────────┘
                             │  dbt build (silver models)
                             ▼
┌─────────────────────────────────────────────────────────────────────┐
│           Silver Layer  ─  silver.stg_*  (typed, cleaned)           │
│    stg_orders · stg_customers · stg_products · stg_order_items      │
│           stg_exchange_rates · stg_countries                        │
└────────────────────────────┬────────────────────────────────────────┘
                             │  dbt build (gold models)
                             ▼
┌─────────────────────────────────────────────────────────────────────┐
│            Gold Layer  ─  gold.*  (analytics-ready)                 │
│   dim_customers · dim_products · fct_orders · fct_order_items       │
│   mart_daily_revenue · mart_customer_ltv · mart_product_performance │
│                   fct_revenue_forecast                              │
└────────────────────────────┬────────────────────────────────────────┘
                             │  Evidence.dev (reads DuckDB directly)
                             ▼
┌─────────────────────────────────────────────────────────────────────┐
│              Analytics Dashboard  (localhost:3000)                  │
│       Overview · Revenue · Customers · Products                     │
└─────────────────────────────────────────────────────────────────────┘
```

All transformation logic is SQL (dbt). All orchestration logic is Python (Dagster). The warehouse is a single DuckDB file — no database server required.

---

## Data Flow

1. **Ingest** — Five extractors fetch data from external APIs and write date-partitioned JSON files to `data/bronze/`. Each file is wrapped in a metadata envelope (source name, timestamp, record count, MD5 checksum).

2. **Load** — `BronzeLoader` reads all bronze JSON files and loads them into DuckDB's `bronze` schema. Reference tables (products, customers, exchange rates, countries) snapshot the latest file. The orders table accumulates all dates and deduplicates by `order_id`. Order line items are unpacked from the nested `items` array into a separate table.

3. **Transform (Silver)** — dbt staging models clean, type-cast, and validate the raw data. Incremental models (`stg_orders`, `stg_order_items`) process only new records using a 3-day lookback window.

4. **Transform (Gold)** — dbt mart models join silver tables, normalize all monetary amounts to USD via live exchange rates, compute RFM segmentation scores, and produce analytics-ready aggregations.

5. **Forecast** — A Dagster asset reads the last 90 days of daily revenue, fits a Holt-Winters Exponential Smoothing model, and writes a 14-day forecast with confidence intervals back to DuckDB.

6. **Detect Anomalies** — After every successful pipeline run, a Dagster sensor checks whether the most recent day's revenue has dropped more than 30% below its 7-day rolling average. Alerts surface in the Dagster UI.

7. **Serve** — Evidence.dev reads the DuckDB file directly and renders an interactive dashboard with date filters, dropdowns, charts, and data tables.

---

## Project Structure

```
etl_pipeline/
├── ingestion/
│   ├── base.py                     # BaseExtractor: HTTP client, retry, envelope, save
│   ├── extractors/
│   │   ├── products.py             # FakeStore API — 20-product catalog
│   │   ├── customers.py            # RandomUser API — 200 customer profiles
│   │   ├── exchange_rates.py       # Frankfurter API — 10 FX rates (ECB)
│   │   ├── countries.py            # REST Countries API — 250 country records
│   │   ├── orders.py               # Faker synthetic orders (default)
│   │   └── stripe_orders.py        # Stripe sandbox orders (when STRIPE_API_KEY set)
│   └── loaders/
│       └── bronze_loader.py        # JSON → DuckDB bronze schema
│
├── orchestration/
│   ├── assets/
│   │   ├── bronze_assets.py        # Dagster assets for each bronze source
│   │   ├── dbt_assets.py           # dbt build wrapped as Dagster asset
│   │   └── forecast_assets.py      # Holt-Winters forecast asset
│   ├── sensors/
│   │   └── anomaly_sensor.py       # Revenue drop detection post-pipeline
│   ├── definitions.py              # Assets, jobs, schedules, sensors, resources
│   ├── cli.py                      # etl ingest / load / transform / run_all
│   └── workspace.yaml
│
├── transformation/                 # dbt project
│   ├── models/
│   │   ├── bronze/sources.yml      # Source declarations + dbt-expectations tests
│   │   ├── silver/
│   │   │   ├── stg_orders.sql      # Incremental: type-cast, status flags, FX code
│   │   │   ├── stg_customers.sql   # Age cohorts, email validation
│   │   │   ├── stg_products.sql    # Price/rating parsing
│   │   │   ├── stg_order_items.sql # Incremental: line items, discount flags
│   │   │   ├── stg_exchange_rates.sql
│   │   │   └── stg_countries.sql   # Region code normalization
│   │   └── gold/
│   │       ├── dim_customers.sql   # + country/region enrichment
│   │       ├── dim_products.sql    # + price tier, popularity tier
│   │       ├── fct_orders.sql      # Incremental: USD normalization via FX
│   │       ├── fct_order_items.sql # Incremental: product + customer context
│   │       ├── mart_daily_revenue.sql        # Daily aggregation + 7d rolling avg
│   │       ├── mart_customer_lifetime_value.sql  # LTV + RFM segmentation
│   │       ├── mart_product_performance.sql  # Product sales metrics
│   │       └── schema.yml          # dbt tests for gold models
│   ├── macros/
│   ├── packages.yml                # dbt-expectations
│   └── profiles.yml
│
├── frontend/                       # Evidence.dev dashboard
│   ├── pages/
│   │   ├── index.md                # Overview: KPIs, revenue, categories, RFM
│   │   ├── revenue.md              # Daily/monthly revenue, forecast
│   │   ├── customers.md            # RFM segments, LTV by region/age
│   │   └── products.md             # Category revenue, scatter, product table
│   └── sources/ecommerce/          # SQL queries that feed each page
│
├── tests/
│   ├── unit/
│   │   ├── test_extractors.py      # All extractors with mocked HTTP
│   │   ├── test_bronze_loader.py   # Loader with temp DuckDB
│   │   ├── test_anomaly_sensor.py  # Sensor with seeded in-memory DuckDB (14 tests)
│   │   └── test_stripe_extractor.py  # Stripe mapper with mocked API (18 tests)
│   └── integration/
│       └── test_pipeline.py        # End-to-end: extractors → loader → DuckDB
│
├── monitoring/
│   └── logging_config.py           # structlog: colored console dev / JSON prod
│
├── .env.example                    # All environment variables documented
├── pyproject.toml                  # Dependencies, scripts, ruff, mypy, pytest
├── docker-compose.yml              # dagster-webserver + dagster-daemon services
└── Dockerfile
```

---

## Tech Stack

| Tool | Version | Role |
|---|---|---|
| **Python** | 3.11 | Core language |
| **Dagster** | ≥1.7 | Pipeline orchestrator — assets, jobs, schedules, sensors, UI |
| **dbt-core + dbt-duckdb** | ≥1.8 | SQL transformation framework with DuckDB adapter |
| **DuckDB** | ≥0.10 | Embedded analytical warehouse — single `.duckdb` file, no server |
| **Evidence.dev** | npm | BI dashboard — Markdown + SQL → interactive charts |
| **Stripe Python SDK** | ≥7.0 | Sandbox PaymentIntent seeding and extraction |
| **statsmodels** | ≥0.14 | Holt-Winters Exponential Smoothing for revenue forecast |
| **httpx** | ≥0.27 | Async HTTP client for API extractors |
| **tenacity** | ≥8.3 | Declarative retry logic (3 attempts, exponential backoff) |
| **pandas** | ≥2.2 | DataFrame manipulation in the bronze loader |
| **Faker** | ≥25 | Deterministic synthetic order generation (seed=42) |
| **structlog** | ≥24.1 | Structured logging — colored console (dev), JSON (prod) |
| **pydantic** | ≥2.7 | Data validation |
| **click** | ≥8.1 | CLI framework (`etl` command) |
| **pytest + pytest-cov** | ≥8.2 | Test runner with coverage |
| **ruff** | ≥0.4 | Linter and formatter |
| **mypy** | ≥1.10 | Static type checking (strict mode) |
| **Docker / Compose** | — | Containerised Dagster webserver + daemon |

---

## Data Sources

| Source | API | Records | Refresh |
|---|---|---|---|
| **Products** | [FakeStore API](https://fakestoreapi.com) | 20 products | Full snapshot per run |
| **Customers** | [RandomUser.me](https://randomuser.me) | 200 profiles | Full snapshot per run |
| **Exchange Rates** | [Frankfurter (ECB)](https://www.frankfurter.app) | 10 currency pairs | Full snapshot per run |
| **Countries** | [REST Countries v3](https://restcountries.com) | 250 countries | Full snapshot per run |
| **Orders** | Faker (synthetic) or Stripe sandbox | 500/run (configurable) | Incremental accumulation |

All extractors use `httpx` for HTTP and `tenacity` for retry (3 attempts, exponential backoff from 2s to 10s). Each raw file is wrapped in a metadata envelope containing the source name, extraction timestamp, record count, and an MD5 checksum for integrity verification.

---

## Medallion Architecture

### Bronze — Raw Ingestion

Date-partitioned JSON files at `data/bronze/<source>/YYYY-MM-DD.json`. No transformation — records are stored exactly as received, wrapped in a metadata envelope. Loaded into DuckDB `bronze.raw_*` tables by `BronzeLoader`.

Reference tables (products, customers, exchange rates, countries) use the latest file only. The orders table accumulates all dates and deduplicates by `order_id`. Order line items are unpacked from the nested `items` array into `bronze.raw_order_items`.

### Silver — Typed and Cleaned

Six dbt staging models, all in the `silver` schema:

| Model | Key Transformations |
|---|---|
| `stg_orders` | Type casting · status/payment/shipping normalisation · USD currency flag · fulfillment days · validity flags · **incremental (3-day lookback)** |
| `stg_customers` | Email normalisation · `full_name` · age cohort bucketing (gen_z / millennial / gen_x / boomer_plus) · email and age validity flags |
| `stg_products` | Price casting · `rating.rate` + `rating.count` extraction via DuckDB dot-notation · price/title/rating quality flags |
| `stg_order_items` | Numeric casting · `gross_line_total` (pre-discount) · `has_discount` flag · **incremental (new order_ids only)** |
| `stg_exchange_rates` | `decimal(18,8)` precision · `inverse_rate` = 1/rate · zero-rate filter |
| `stg_countries` | ISO code uppercasing · UN region → 4-letter code (AMER / EMEA / APAC / OTHER) |

Data quality is enforced at the bronze source boundary via `dbt-expectations` tests: primary-key uniqueness, not-null checks, value range tests (prices, order totals, exchange rates).

### Gold — Analytics-Ready

Seven dbt models in the `gold` schema:

#### Dimensions

**`dim_customers`** — Joins `stg_customers` to `stg_countries` on country code, adding `region`, `subregion`, `region_code`, `country_currency`, and `country_language`.

**`dim_products`** — Enriches `stg_products` with:
- `price_tier`: budget (<$20) · mid_range (<$50) · premium (<$150) · luxury (≥$150)
- `popularity_tier`: high (≥400 ratings) · medium (≥200) · low (<200)

#### Facts

**`fct_orders`** *(incremental, 3-day lookback)* — Joins orders to exchange rates and normalises all monetary amounts to USD via a two-step conversion chain: `order_currency → EUR (inverse_rate) → USD (EUR/USD rate)`. Adds date truncations and date parts (year, month, week, day_of_week) for time-series slicing.

**`fct_order_items`** *(incremental, 3-day lookback)* — Enriches line items with order context (FX rate, status, customer_id) and product context (name, category, tier). Computes `line_total_usd` and `gross_line_total_usd`.

#### Marts

**`mart_daily_revenue`** — Aggregates non-cancelled orders by day: `gross_revenue_usd`, `net_revenue_usd`, `avg_order_value_usd`, `avg_fulfillment_days`, gift order counts, fulfilment status counts. Window functions add:
- `revenue_7d_avg_usd` — 7-row rolling average (used by the anomaly sensor)
- `revenue_wow_delta_usd` — week-over-week absolute delta

**`mart_customer_lifetime_value`** — Per-customer aggregation with total spend, order counts, recency (days since last order), and RFM segmentation. RFM scoring uses `NTILE(5)` quintiles over the full population. Segment labels:

| Segment | Criteria |
|---|---|
| champions | R ≥ 4, F ≥ 4, M ≥ 4 |
| loyal | R ≥ 3, F ≥ 3 |
| new_customers | R ≥ 4, F ≤ 2 |
| at_risk | R ≤ 2, F ≥ 3 |
| lost | R ≤ 2, F ≤ 2 |
| potential_loyalist | all other cases |

**`mart_product_performance`** — Per-product metrics: orders containing product, unique buyers, total units sold, revenue (total and gross), total discounts, avg selling price, avg discount %, and `revenue_rank_in_category` (window function ranking each product within its category by revenue).

---

## Orchestration

Dagster provides the control plane: asset dependency graph, scheduling, sensors, and a web UI.

### Assets

```
bronze_products ──┐
bronze_customers ─┼─→ bronze_orders
bronze_exchange_rates ─┤
bronze_countries ─┘    └─→ bronze_loaded_to_duckdb → ecommerce_dbt_assets → gold_revenue_forecast
```

| Asset | Group | What it does |
|---|---|---|
| `bronze_products` | bronze | Runs `ProductsExtractor`, saves JSON |
| `bronze_customers` | bronze | Runs `CustomersExtractor`, saves JSON |
| `bronze_exchange_rates` | bronze | Runs `ExchangeRatesExtractor`, saves JSON |
| `bronze_countries` | bronze | Runs `CountriesExtractor`, saves JSON |
| `bronze_orders` | bronze | Runs Stripe or Faker extractor (auto-selected by `STRIPE_API_KEY`), saves JSON |
| `bronze_loaded_to_duckdb` | bronze | Loads all JSON files into DuckDB `bronze.*`, returns row count metadata |
| `ecommerce_dbt_assets` | dbt | Runs `dbt build` — all silver + gold models and their tests |
| `gold_revenue_forecast` | gold | Fits Holt-Winters model, writes 14-day forecast to `gold.fct_revenue_forecast` |

### Jobs

| Job | Selection | Description |
|---|---|---|
| `full_etl_pipeline` | All assets | End-to-end: ingest → load → transform → forecast |
| `ingestion_only` | Bronze group | Re-ingest without running dbt |

### Schedule

`daily_full_etl` — runs `full_etl_pipeline` every day at **03:00 UTC**.

### Sensor

`revenue_anomaly_sensor` — fires after every successful `full_etl_pipeline` run. See [Anomaly Detection](#anomaly-detection).

### Web UI

Start with `dagster dev` or Docker Compose and open `http://localhost:3000`.

---

## Analytics Dashboard

Built with [Evidence.dev](https://evidence.dev) — Markdown pages with embedded SQL that render as interactive charts. Connects directly to `data/ecommerce.duckdb` via the `@evidence-dev/duckdb` connector.

### Pages

#### Overview (`/`)
Executive summary with a date-range filter (default: last 90 days).
- KPI tiles: gross revenue · total orders · avg order value · days of data
- Area line chart: daily revenue + 7-day rolling average
- Horizontal bar chart: revenue by product category
- Donut chart + table: order status breakdown
- Bar chart: customers per RFM segment

#### Revenue Analytics (`/revenue`)
Deep-dive revenue performance.
- Daily revenue area chart (with 7-day avg)
- Monthly bar chart + summary table (orders, customers, revenue, AOV, fulfillment)
- Avg order value trend
- Avg fulfillment days trend
- Payment method donut chart + table
- **14-day forecast**: actual vs forecast line chart · confidence interval chart · forecast data table

#### Customer Analytics (`/customers`)
Customer segmentation and lifetime value.
- Side-by-side bar charts: customer count + avg LTV per RFM segment
- Segment summary table
- Total LTV by world region
- Avg LTV by age cohort
- Filterable top-customers table (filter by RFM segment and region)

#### Product Performance (`/products`)
Product catalog analytics.
- Revenue by category (horizontal bar chart)
- Revenue by price tier (donut + table)
- Scatter plot: units sold vs revenue (point size = rating, colour = category)
- Filterable product table (filter by category and price tier)

### Starting the Dashboard

```bash
cd frontend
npm install
npm run dev
# Open http://localhost:3000
```

---

## Revenue Forecasting

After each pipeline run, the `gold_revenue_forecast` Dagster asset:

1. Reads the last **90 days** of `gross_revenue_usd` from `mart_daily_revenue`
2. Fits an **Exponential Smoothing (Holt-Winters)** model — additive trend, no seasonality
3. Generates a **14-day point forecast**
4. Computes a **confidence interval** as ±1.5 × standard deviation of in-sample residuals (lower bound clipped at 0)
5. Writes `date`, `forecasted_revenue_usd`, `lower_bound_usd`, `upper_bound_usd`, `model`, `generated_at` to `gold.fct_revenue_forecast`

The Revenue dashboard page renders the forecast alongside actual revenue, with a shaded confidence band.

Both the training window and forecast horizon are configurable via environment variables:
```
FORECAST_TRAINING_DAYS=90   # default
FORECAST_DAYS=14            # default
```

---

## Anomaly Detection

The `revenue_anomaly_sensor` runs automatically after every successful pipeline run.

**Logic:**
```
drop_pct = (revenue_7d_avg_usd - gross_revenue_usd) / revenue_7d_avg_usd × 100
```

If `drop_pct > 30%` an alert is raised. The sensor:
- Only evaluates the most recent **completed** day (`date < current_date`) to prevent false positives from partially-accumulated intraday data
- Emits a structured `structlog` WARNING with: date, today's revenue, 7-day average, drop percentage
- Raises an Exception that surfaces as an error event in the Dagster UI

**Configuration:**
```
REVENUE_ANOMALY_THRESHOLD=0.30   # 30% drop triggers alert
```

**Testing the sensor manually:**
```bash
python -c "
from orchestration.sensors.anomaly_sensor import _check_revenue_anomaly
_check_revenue_anomaly('data/ecommerce.duckdb')
"
```

---

## Stripe Sandbox Integration

The pipeline supports a real Stripe API integration as a drop-in replacement for Faker synthetic orders.

### How it works

When `STRIPE_API_KEY=sk_test_...` is set:
1. **Seed** (first run with `STRIPE_SEED_ORDERS=true`) — creates test `PaymentIntent` objects in Stripe sandbox with all order data stored in the `metadata` field
2. **Extract** — lists PaymentIntents via `stripe.PaymentIntent.list().auto_paging_iter()` and maps Stripe fields to the internal order schema

Both extractors produce **identical output schemas** — the rest of the pipeline (loader, dbt, dashboard) doesn't change.

### Status mapping

| Stripe status | Internal status |
|---|---|
| `succeeded` | `delivered` |
| `processing` | `processing` |
| `requires_capture` | `shipped` |
| `requires_payment_method` | `pending` |
| `canceled` | `cancelled` |

### Setup

```bash
# .env
STRIPE_API_KEY=sk_test_...     # from dashboard.stripe.com/test/apikeys
STRIPE_SEED_ORDERS=true        # set to true on first run only
```

After seeding, set `STRIPE_SEED_ORDERS=false` to avoid creating duplicate PaymentIntents on subsequent runs. View created PaymentIntents at `dashboard.stripe.com/test/payments`.

---

## Getting Started

### Prerequisites

- Python 3.11+
- Node.js 18+ (for the Evidence.dev dashboard)
- Git

### Installation

```bash
# Clone the repository
git clone https://github.com/manaspandey30/etl_pipeline.git
cd etl_pipeline

# Create a virtual environment
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

# Install Python dependencies
pip install -e ".[dev]"

# Install dbt packages
dbt deps --project-dir transformation --profiles-dir transformation

# Set up environment variables
cp .env.example .env
# Edit .env as needed (defaults work for local development)

# Install dashboard dependencies
cd frontend && npm install && cd ..
```

---

## Running the Pipeline

### Option 1 — Dagster UI (recommended)

```bash
dagster dev
# Open http://localhost:3000
# Materialise assets individually or run the full_etl_pipeline job
```

### Option 2 — CLI

```bash
# Full pipeline: ingest → load → transform
etl run_all

# Individual steps
etl ingest            # all sources
etl ingest --source orders
etl load
etl transform
```

### Option 3 — Dagster jobs via CLI

```bash
dagster job execute -j full_etl_pipeline -m orchestration.definitions
dagster job execute -j ingestion_only -m orchestration.definitions
```

### View the dashboard

```bash
cd frontend
npm run dev
# Open http://localhost:3000
```

---

## Testing

```bash
# Run all tests with coverage
pytest

# Unit tests only (fast, no network)
pytest tests/unit/ -v

# Integration tests
pytest tests/integration/ -v

# Specific test file
pytest tests/unit/test_anomaly_sensor.py -v
pytest tests/unit/test_stripe_extractor.py -v
```

Test coverage includes:
- All five API extractors (mocked HTTP)
- Bronze loader (temporary DuckDB)
- Anomaly sensor — 14 tests with seeded in-memory DuckDB
- Stripe extractor — 18 tests with mocked Stripe API
- End-to-end integration test

---

## Configuration

All configuration is via environment variables. Copy `.env.example` to `.env` and edit as needed.

| Variable | Default | Description |
|---|---|---|
| `PIPELINE_ENV` | `development` | `development` · `staging` · `production` |
| `LOG_LEVEL` | `INFO` | Python log level |
| `BRONZE_PATH` | `data/bronze` | Directory for raw JSON files |
| `DUCKDB_PATH` | `data/ecommerce.duckdb` | DuckDB warehouse file path |
| `ORDERS_PER_RUN` | `500` | Number of orders to generate per run |
| `ORDER_DATE_RANGE_DAYS` | `90` | Orders span last N days |
| `DAGSTER_HOME` | `.dagster` | Dagster storage directory |
| `STRIPE_API_KEY` | *(empty)* | Stripe test key (`sk_test_...`). If blank, Faker is used. |
| `STRIPE_SEED_ORDERS` | `false` | Set `true` on first run to seed Stripe sandbox |
| `REVENUE_ANOMALY_THRESHOLD` | `0.30` | Revenue drop % that triggers an alert |
| `FORECAST_TRAINING_DAYS` | `90` | Days of history used to train the forecast model |
| `FORECAST_DAYS` | `14` | Number of days to forecast |
| `DBT_TARGET` | `dev` | dbt target profile |

---

## Docker Deployment

The `docker-compose.yml` runs two services: the Dagster webserver (UI) and the Dagster daemon (scheduler + sensors).

```bash
# Build and start
docker-compose up --build

# Open the Dagster UI
http://localhost:3000

# Stop
docker-compose down
```

The `data/` directory is mounted as a volume so the DuckDB file persists between container restarts.

---

## Key Design Decisions

**DuckDB as the single warehouse** — No database server to manage. DuckDB runs in-process, reads Parquet/JSON natively, and is fast enough for this scale. Evidence.dev reads the same file directly, eliminating the need for a separate API layer.

**Medallion architecture in dbt** — Bronze stays raw (no transformation in SQL). Silver is for cleaning and typing. Gold is for business logic. This separation makes debugging straightforward — you can inspect any layer independently.

**Incremental models with a lookback window** — Rather than re-processing the full history on every run, silver and gold fact tables only process records newer than `max(date) - 3 days`. The 3-day buffer catches late-arriving records (orders that are updated after initial ingestion).

**Faker as the default, Stripe as an upgrade** — The Faker extractor works with zero external dependencies, making the project easy to run locally without any API keys. Adding a real `STRIPE_API_KEY` upgrades orders to real Stripe sandbox data with no other changes.

**Anomaly sensor on completed days only** — Checking today's revenue mid-run would produce false alerts because only a fraction of the day's orders have been processed. The sensor filters to `date < current_date` to ensure it only evaluates complete daily aggregations.
