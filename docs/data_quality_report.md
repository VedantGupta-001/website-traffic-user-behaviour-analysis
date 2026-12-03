# Data Quality Report — Project 28 (Website Traffic & User Behaviour)

> **Synthetic Data Disclosure:** The raw dataset (`data/raw/web_events_raw.csv`) and manual verification sample (`data/raw/manual_verify_sample.csv`) are **synthetically generated** via `src/generate_sample_data.py`. All user journeys, bot bursts, timezone offsets, and data-quality anomalies are artificially simulated to test and demonstrate the pipeline.

## 1. Ingestion & Cleansing Summary

- **Raw Input File**: `data/raw/web_events_raw.csv`
- **Total Raw Records Read**: **6,288**
- **Clean Human Events Retained**: **5,955** (94.70%)
- **Total Rejected / Filtered Records**: **333** (5.30%)
- **Non-UTC Timestamps Normalized to UTC**: **3,721**
- **Audit Trail Output**: `data/processed/rejected_bot_and_invalid_events.csv`

## 2. Breakdown of Rejected Records by Rule

| Rejection Rule | Category | Records Removed | % of Raw |
|---|---|---:|---:|
| `bot_user_agent` | Known crawler / scraper / headless UA | 204 | 3.24% |
| `bot_burst_traffic` | Behavioral burst (>= 12 hits in <= 10s) | 80 | 1.27% |
| `duplicate_event_id` | Exact duplicate `event_id` | 25 | 0.40% |
| `missing_id` | Missing `user_id` or `event_id` | 10 | 0.16% |
| `invalid_timestamp` | Unparseable / malformed timestamp | 8 | 0.13% |
| `missing_page_path` | Blank `page_path` | 6 | 0.10% |

## 3. Standardization & Sessionisation Controls

- **Timezone Normalization**: Mixed offsets (`+05:30`, `-05:00`, `+01:00`, `+08:00`, `+10:00`, `Z`) parsed via ISO-8601 and converted to UTC (`event_ts_utc`).
- **URL Canonicalization**: Query parameters stripped, paths lowercased, trailing slashes trimmed (preserving `/`).
- **30-Minute Inactivity Window**: Clean events grouped by `user_id`, ordered by `(event_ts_utc, event_id)`, and split whenever consecutive inactivity exceeds `1800` seconds.
- **Resulting Clean Entities**: **750** unique users across **1,593** sessions.
