# Manual Session Count & KPI Verification (`manual_verify_sample.csv`)

To satisfy the verification requirement (*"verify session counts manually"*), `data/raw/manual_verify_sample.csv` contains **14 raw events** designed to exercise every key test case by hand.

## 1. Hand-Calculated Trace

| Raw Event(s) | User | Test Case | Expected Outcome |
|---|---|---|---|
| `EVT_M01` (10:00Z `/`), `EVT_M02` (10:10Z `/products/`) | `M_U1` | 10-min gap + trailing slash URL normalization | **Session `M_U1_S001`**: 2 page views, `is_bounce = 0`, `/products/` -> `/products` |
| `EVT_M01` (duplicate row) | `M_U1` | Duplicate `event_id` | **Rejected** (`duplicate_event_id`) |
| `EVT_M03` (10:45Z `/pricing`) | `M_U1` | 35-min gap (>30 min timeout) + single page | **Session `M_U1_S002`**: new session, 1 page view, `is_bounce = 1` |
| `EVT_M04` (`05:25+05:30` = `23:55Z` Oct 10), `EVT_M05` (`23:59Z` Oct 10), `EVT_M06`–`EVT_M09` (`05:32`–`05:38+05:30` = `00:02`–`00:08Z` Oct 11) | `M_U2` | Mixed timezones (`+05:30` & `Z`) crossing UTC midnight within 13 min | **Session `M_U2_S001`**: single session (starts `2026-10-10T23:55:00Z`), full 5-step purchase (`$120.00`), `is_bounce = 0` |
| `EVT_M10` (`18:00-05:00` = `23:00Z` Oct 10 `/blog`) | `M_U3` | EST (`-05:00`) timezone + single-page session | **Session `M_U3_S001`**: 1 page view, `is_bounce = 1` |
| `EVT_M11`, `EVT_M12` (`Googlebot/2.1`) | `M_BOT1` | Bot user-agent traffic | **Rejected** (2 rows, `bot_user_agent`) |
| `EVT_M13` (`bad-timestamp`) | `M_U3` | Malformed timestamp | **Rejected** (1 row, `invalid_timestamp`) |

## 2. Hand Totals vs. Pipeline & SQL Output

| Check | Hand Calculation | Python Pipeline | SQL Verification | Status |
|---|---:|---:|---:|---|
| Raw Events | 14 | 14 | — | Match |
| Rejected Events | 4 (1 dup + 2 bot + 1 bad ts) | 4 | — | Match |
| Clean Human Events | 10 | 10 | — | Match |
| Total Sessions | 4 | 4 | 4 | Match |
| Bounce Sessions | 2 (`M_U1_S002`, `M_U3_S001`) | 2 | 2 | Match |
| Bounce Rate % | 50.00% | 50.00% | 50.00% | Match |
| Funnel Step 5 Purchases | 1 (`M_U2_S001`) | 1 | 1 | Match |
| Total Revenue (USD) | $120.00 | $120.00 | $120.00 | Match |
