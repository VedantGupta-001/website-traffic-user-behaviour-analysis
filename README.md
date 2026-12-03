# Project 28: Website Traffic and User Behaviour Analysis

**Domain:** Operations, IT and Supply Chain  
**Stack:** Python 3.11+ (cleaning, timezone normalization, bot detection, 30-min sessionisation) · Oracle SQL (Star-Schema DDL, External Table/SQL*Loader templates, funnel/bounce queries, views) · SQLite (local SQL parity verification) · Power BI (DAX measures, 3-page dashboard specification, theme)

> **Synthetic Data Disclosure:** The raw datasets in this repository ([web_events_raw.csv](data/raw/web_events_raw.csv) and [manual_verify_sample.csv](data/raw/manual_verify_sample.csv)) are **synthetically generated** by [src/generate_sample_data.py](src/generate_sample_data.py). All user journeys, bot bursts, timezone offsets, bounce patterns, conversion rates, and revenue figures are artificially simulated to test and demonstrate the analytics pipeline.

---

## Architecture & Pipeline Flow

```text
Raw Events CSV (mixed TZ, bots, dupes, noisy URLs)
   │
   ▼  src/clean_and_sessionise.py
   ├─► Validation & Deduplication (missing IDs/paths, invalid types/TS, dup event_ids)
   ├─► Timezone Normalization (mixed ISO offsets -> UTC microsecond precision)
   ├─► 2-Layer Bot Filtering (UA signature regex + burst velocity >=12 hits in <=10s)
   └─► 30-Min Sessionisation (exact timedelta > 1800s split + sequential funnel flags)
         │
         ├──► data/processed/*.csv (Star Schema + rejected_bot_and_invalid_events.csv)
         ├──► data/analytics.db (SQLite mirror for automated SQL parity tests)
         ├──► sql/oracle/*.sql (Oracle 19c/21c DDL, load templates, queries, views)
         └──► powerbi/* (Hardened DAX measures, theme & 3-page dashboard blueprint)
```

---

## Key Test Cases & Technical Controls

- **Bot Traffic Filtering**: Removes both signature crawlers (`Googlebot`, `bingbot`, `python-requests`, `curl`, `HeadlessChrome`, `Scrapy`) and behavioral burst bots (`>= 12` hits within `10` seconds).
- **Single-Page Sessions & Bounce Rate**: Flags sessions with `page_view_count = 1 AND event_count = 1` as bounces and computes overall, channel-level, and landing-page bounce rates.
- **Timezone Precision & UTC Normalization**: Normalizes mixed ISO-8601 offsets (`Z`, `+05:30`, `-05:00`, `+01:00`, `+08:00`, `+10:00`, plus naive fallback) to UTC with 6-digit microsecond precision (`%Y-%m-%dT%H:%M:%S.%fZ`), preserving session continuity across UTC midnight.
- **30-Minute Session Boundary Precision**: Uses exact `timedelta(seconds=1800)` in Python, integer microsecond arithmetic (`unixepoch(...) * 1000000 + microseconds > 1800000000`) in SQLite, and `SYS_EXTRACT_UTC` interval arithmetic in Oracle SQL so events `<= 1800s` apart stay in the same session while `> 1800s` start a new session.
- **Sequential Funnel Parity**: Python, SQLite, and Oracle SQL all use chained chronological stage matching (`Visit -> Product Viewed -> Added to Cart -> Checkout Started -> Purchase Complete`), ensuring out-of-order page hits do not falsely trigger or block later stages.

---

## Repository Structure

```text
project_28_website_traffic_analysis/
├── data/
│   ├── raw/
│   │   ├── web_events_raw.csv          # Synthetic 6,288-row clickstream log
│   │   └── manual_verify_sample.csv    # 14-row hand-traceable verification sample
│   └── processed/                      # Star-schema CSVs, DQ audit log, JSON summaries
├── docs/
│   ├── problem_statement_and_kpis.md   # Business context & mathematical KPI definitions
│   ├── star_schema_diagram.md          # Mermaid ER / Star-Schema diagram
│   ├── data_quality_report.md          # Rejection breakdown & cleansing audit
│   ├── insights_summary.md             # Funnel, channel, page & device insights
│   ├── manual_verification.md          # Hand-checked trace vs Python & SQL
│   └── demo_script.md                  # 2–3 minute demo walkthrough script
├── notebooks/
│   └── project28_traffic_analysis.ipynb # Executed EDA notebook with inline SVG charts
├── powerbi/
│   ├── dax_measures.dax                # Hardened DAX measure library
│   ├── powerbi_build_guide.md          # 3-page dashboard spec, slicers & drill-downs
│   └── theme.json                      # Custom Power BI visual theme
├── sql/oracle/
│   ├── 01_ddl_star_schema.sql          # Oracle 19c/21c DDL (TIMESTAMP(6) WITH TIME ZONE)
│   ├── 02_load_data.sql                # External Table & SQL*Loader templates
│   ├── 03_analytics_queries.sql        # Chained-CTE funnel, bounce, top pages & LAG check
│   └── 04_views.sql                    # Power BI reporting views
├── src/
│   ├── config.py
│   ├── generate_sample_data.py
│   ├── clean_and_sessionise.py
│   ├── sql_analysis.py
│   └── generate_reports.py
└── tests/
    └── test_project28.py               # Automated unit, edge-case & parity test suite
```

---

## Quickstart (Run & Verify Locally)

Core scripts and tests require only Python 3.11+ standard library (`jupyter` / `nbconvert` is optional for re-executing the notebook).

```powershell
cd project_28_website_traffic_analysis

# 1. Generate synthetic raw datasets
python -m src.generate_sample_data

# 2. Clean, normalize timezones, filter bots, sessionise & load SQLite
python -m src.clean_and_sessionise

# 3. Run SQL funnel, bounce, top pages, traffic source & LAG() parity queries
python -m src.sql_analysis

# 4. Generate Data Quality, Insights & Manual Verification reports
python -m src.generate_reports

# 5. Run full automated test suite
python -m unittest discover -s tests -v
```

---

## Deliverables & Verification Status

| Deliverable | Artifact | Verification Status |
|---|---|---|
| Problem statement & KPI definitions | `docs/problem_statement_and_kpis.md` | Complete |
| ER / star-schema diagram | `docs/star_schema_diagram.md` | Complete |
| Python cleaning script & EDA notebook | `src/clean_and_sessionise.py`, `notebooks/project28_traffic_analysis.ipynb` | Executed & tested |
| Oracle SQL scripts (DDL, load, queries, views) | `sql/oracle/01..04_*.sql` | Reviewed; logic cross-verified via SQLite (`src/sql_analysis.py`). *Not executed on live Oracle DB (Oracle not installed locally).* |
| Power BI dashboard (`.pbix`) with slicers & drill-down | `powerbi/dax_measures.dax`, `powerbi/powerbi_build_guide.md`, `powerbi/theme.json` | 3-page spec & DAX measures ready. *`.pbix` binary requires Power BI Desktop (not installed locally).* |
| Data-quality report & insights summary | `docs/data_quality_report.md`, `docs/insights_summary.md` | Auto-generated from verified outputs |
| Manual session count verification | `docs/manual_verification.md` | Hand-verified & asserted in `tests/test_project28.py` |
| Demo video | `docs/demo_script.md` | Script ready; video recording pending manual capture |
