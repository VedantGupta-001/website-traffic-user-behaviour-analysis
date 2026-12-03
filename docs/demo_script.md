# Demo Video Walkthrough Script (2–3 Minutes)

Use this script when recording the final project walkthrough video:

1. **0:00 – 0:30 | Problem & Architecture**:
   - Introduce Project 28 (*Website Traffic and User Behaviour Analysis*).
   - Show `docs/star_schema_diagram.md` and explain why raw clickstream logs require bot removal, timezone normalization, and 30-minute sessionisation.
2. **0:30 – 1:15 | Python Pipeline & Key Test Cases**:
   - Run `python -m src.clean_and_sessionise` and `python -m unittest discover -s tests -v`.
   - Highlight `docs/data_quality_report.md` (bot UA + burst bot filtering, duplicate `event_id` removal, `+05:30` / `-05:00` / `Z` timezone normalization) and `docs/manual_verification.md`.
3. **1:15 – 2:00 | Oracle SQL & Parity Verification**:
   - Show `sql/oracle/01_ddl_star_schema.sql`, `03_analytics_queries.sql`, and `04_views.sql`.
   - Demonstrate `python -m src.sql_analysis` proving the SQL `LAG()` window function reproduces the exact Python session count and funnel numbers.
4. **2:00 – 2:45 | Power BI Dashboard & Insights**:
   - Walk through the 3 Power BI report pages built from `powerbi/powerbi_build_guide.md` and `powerbi/dax_measures.dax`.
   - Demonstrate interactive slicers (Date, Channel, Device, Country) and drill-down on `channel_group -> source_name`, summarizing recommendations from `docs/insights_summary.md`.
