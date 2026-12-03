# Power BI Dashboard Build Guide (Project 28: Website Traffic & User Behaviour)

> **Availability Notice:** Power BI Desktop is not installed in the build environment, so a compiled `.pbix` binary could not be generated automatically. All star-schema CSVs (`data/processed/*.csv`), Oracle reporting views (`sql/oracle/04_views.sql`), visual theme (`powerbi/theme.json`), and hardened DAX measures (`powerbi/dax_measures.dax`) are ready to import directly into Power BI Desktop on Windows.

---

## 1. Data Connection & Star-Schema Model

Import the 6 star-schema CSV files from `data/processed/` (or connect to Oracle via `sql/oracle/04_views.sql` / base tables):

| Table | Role | Relationships (Cardinality & Filter Direction) |
|---|---|---|
| `dim_date` | Date dimension (UTC calendar) | `dim_date[date_key]` `1 -> *` `fact_sessions[date_key]` (Active, Single) |
| `dim_traffic_sources` | Channel / Source / Medium | `dim_traffic_sources[source_key]` `1 -> *` `fact_sessions[source_key]` (Active, Single) |
| `dim_users` | Visitor dimension | `dim_users[user_key]` `1 -> *` `fact_sessions[user_key]` (Active, Single) |
| `dim_pages` | Page catalog & funnel stages | `dim_pages[page_key]` `1 -> *` `fact_events[page_key]` (Active, Single);<br>`dim_pages[page_key]` `1 -> *` `fact_sessions[entry_page_key]` (Inactive — activated via `USERELATIONSHIP`);<br>`dim_pages[page_key]` `1 -> *` `fact_sessions[exit_page_key]` (Inactive — activated via `USERELATIONSHIP`) |
| `fact_sessions` | Session fact (1 row / session) | `fact_sessions[session_id]` `1 -> *` `fact_events[session_id]` (Active, Single) |
| `fact_events` | Event fact (1 row / event) | Filtered by `fact_sessions` and `dim_pages` |

Apply `powerbi/theme.json` via **View -> Themes -> Browse for themes**. Mark percentage measures (`Bounce Rate %`, `Overall Conversion Rate %`, `Cart Abandonment Rate %`, `Checkout Abandonment Rate %`, `Landing Bounce Rate %`) as **Percentage (2 decimals)** and currency measures (`Total Revenue USD`, `Average Order Value`, `Revenue per Session`) as **USD ($)**.

---

## 2. Global Slicers & Drill-Down Hierarchies

### Synced Global Slicers (Top Bar Across All 3 Pages)
1. **Date Range** — `dim_date[full_date]` (Between slider)
2. **Traffic Channel** — `dim_traffic_sources[channel_group]` (Dropdown)
3. **Device Type** — `fact_sessions[device_type]` (Horizontal Tile: Desktop / Mobile / Tablet)
4. **Country** — `fact_sessions[country]` (Dropdown)

### Configured Drill-Down Hierarchies
- **Calendar Hierarchy**: `dim_date[year_num]` -> `dim_date[month_name]` -> `dim_date[full_date]`
- **Acquisition Hierarchy**: `dim_traffic_sources[channel_group]` -> `dim_traffic_sources[source_name]` -> `dim_traffic_sources[medium_name]`
- **Page Hierarchy**: `dim_pages[page_category]` -> `dim_pages[page_path]`

---

## 3. Three-Page Dashboard Specification

### Page 1: Executive Overview
- **KPI Card Strip (Top Row — 6 Cards)**:
  - `Total Sessions`, `Unique Visitors`, `Total Page Views`, `Bounce Rate %`, `Avg Session Duration (Formatted)`, `Overall Conversion Rate %`
- **Line & Clustered Column Chart (Main Trend)**:
  - X-axis: `Calendar Hierarchy` (drillable Month -> Date); Column Y-axis: `Total Sessions`; Line Y-axis: `Bounce Rate %`
- **Clustered Bar Chart (Acquisition Performance)**:
  - Y-axis: `Acquisition Hierarchy` (drillable `channel_group -> source_name -> medium_name`); X-axis: `Total Sessions` & `Overall Conversion Rate %` (small multiples or tooltip)
- **Donut Chart (Device Mix)**:
  - Legend: `fact_sessions[device_type]`; Values: `Total Sessions`
- **Summary Table (Channel Scorecard)**:
  - `channel_group`, `Total Sessions`, `Unique Visitors`, `Bounce Rate %`, `Overall Conversion Rate %`, `Total Revenue USD`

### Page 2: Conversion Funnel
- **KPI Card Strip (5 Cards)**:
  - `Overall Conversion Rate %`, `Cart Abandonment Rate %`, `Cart-to-Checkout Drop-off %`, `Checkout Abandonment Rate %`, `Average Order Value`
- **Funnel Visual (5 Sequential Stages)**:
  - Values in order: `Funnel 1 - Visits` -> `Funnel 2 - Product Views` -> `Funnel 3 - Add to Carts` -> `Funnel 4 - Checkouts Started` -> `Funnel 5 - Purchases`
- **Clustered Column Chart (Stage Conversion Rates)**:
  - Compare `Visit to Product Rate %`, `Product to Cart Rate %`, `Checkout Completion Rate %` across `dim_traffic_sources[channel_group]`
- **Clustered Bar Chart (Revenue & Conversion by Source)**:
  - Y-axis: `Acquisition Hierarchy`; X-axis: `Total Revenue USD` and `Overall Conversion Rate %`
- **Clustered Column Chart (Abandonment by Device)**:
  - X-axis: `fact_sessions[device_type]`; Y-axis: `Cart Abandonment Rate %`, `Checkout Abandonment Rate %`

### Page 3: User Behaviour & Top Pages
- **KPI Card Strip (4 Cards)**:
  - `Pages per Session`, `Engaged Sessions`, `Total Events`, `Avg Session Duration (Sec)`
- **Top Pages Table** (Rows: `Page Hierarchy` -> `page_category` / `page_path`):
  - Values: `Page Views (Event Level)`, `Unique Sessions (Page)`, `Unique Visitors (Page)`, `Landing Sessions (Entry Page)`, `Landing Bounce Rate %`, `Exit Sessions`
- **Scatter Plot (Landing Page Optimization Quadrant)**:
  - Details: `dim_pages[page_path]`; X-axis: `Landing Sessions (Entry Page)`; Y-axis: `Landing Bounce Rate %`; Size: `Page Views (Event Level)` (filter out pages with 0 landing sessions)
- **Matrix / Heatmap (Hourly Traffic Pattern UTC)**:
  - Rows: `dim_date[day_name]`; Columns: `fact_sessions[session_start_hour_utc]`; Values: `Total Sessions` (conditional color formatting)
- **Drill-Through Page (`Session Detail`)**:
  - Target fields: `fact_sessions[session_id]`, `dim_users[user_id]`, `session_start_utc`, `session_duration_sec`, `page_view_count`, `is_bounce`, `revenue_usd`.
