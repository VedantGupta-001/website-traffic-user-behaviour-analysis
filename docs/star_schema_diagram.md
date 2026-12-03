# Star-Schema Architecture & ER Diagram

The analytical warehouse follows a **Kimball Star Schema** centered on two complementary fact tables (`FACT_SESSIONS` at session grain and `FACT_EVENTS` at clickstream-event grain) linked to four conformed dimensions.

```mermaid
erDiagram
    DIM_DATE {
        NUMBER date_key PK
        DATE full_date
        NUMBER year_num
        NUMBER quarter_num
        NUMBER month_num
        VARCHAR2 month_name
        NUMBER day_of_month
        NUMBER day_of_week
        VARCHAR2 day_name
        NUMBER is_weekend
    }

    DIM_USERS {
        NUMBER user_key PK
        VARCHAR2 user_id UK
        TIMESTAMP first_seen_utc
        VARCHAR2 primary_country
        VARCHAR2 primary_device
        VARCHAR2 user_timezone
    }

    DIM_TRAFFIC_SOURCES {
        NUMBER source_key PK
        VARCHAR2 source_name
        VARCHAR2 medium_name
        VARCHAR2 channel_group
    }

    DIM_PAGES {
        NUMBER page_key PK
        VARCHAR2 page_path UK
        VARCHAR2 page_category
        NUMBER funnel_stage_order
    }

    FACT_SESSIONS {
        VARCHAR2 session_id PK
        NUMBER user_key FK
        NUMBER date_key FK
        NUMBER source_key FK
        NUMBER entry_page_key FK
        NUMBER exit_page_key FK
        VARCHAR2 device_type
        VARCHAR2 country
        TIMESTAMP session_start_utc
        TIMESTAMP session_end_utc
        NUMBER session_start_hour_utc
        NUMBER session_duration_sec
        NUMBER event_count
        NUMBER page_view_count
        NUMBER unique_pages_viewed
        NUMBER is_bounce
        NUMBER funnel_step_1_visit
        NUMBER funnel_step_2_product
        NUMBER funnel_step_3_cart
        NUMBER funnel_step_4_checkout
        NUMBER funnel_step_5_purchase
        NUMBER revenue_usd
    }

    FACT_EVENTS {
        VARCHAR2 event_id PK
        VARCHAR2 session_id FK
        NUMBER user_key FK
        NUMBER date_key FK
        NUMBER page_key FK
        NUMBER source_key FK
        TIMESTAMP event_ts_utc
        VARCHAR2 raw_timestamp
        VARCHAR2 raw_timezone
        VARCHAR2 event_type
        NUMBER session_event_seq
        VARCHAR2 device_type
        VARCHAR2 country
        NUMBER revenue_usd
    }

    DIM_DATE ||--o{ FACT_SESSIONS : "session_date"
    DIM_USERS ||--o{ FACT_SESSIONS : "visitor"
    DIM_TRAFFIC_SOURCES ||--o{ FACT_SESSIONS : "first_touch_source"
    DIM_PAGES ||--o{ FACT_SESSIONS : "entry_page"
    DIM_PAGES ||--o{ FACT_SESSIONS : "exit_page"

    FACT_SESSIONS ||--o{ FACT_EVENTS : "contains"
    DIM_DATE ||--o{ FACT_EVENTS : "event_date"
    DIM_USERS ||--o{ FACT_EVENTS : "actor"
    DIM_PAGES ||--o{ FACT_EVENTS : "viewed_page"
    DIM_TRAFFIC_SOURCES ||--o{ FACT_EVENTS : "event_source"
```

## Design Notes
- **Role-Playing Dimension (`DIM_PAGES`)**: Joins directly to `FACT_EVENTS[page_key]` for total page views, and to `FACT_SESSIONS[entry_page_key]` / `FACT_SESSIONS[exit_page_key]` (activated in Power BI via `USERELATIONSHIP`) for landing bounce rate and exit analysis.
- **UTC Standardization**: All timestamps in `FACT_SESSIONS` and `FACT_EVENTS` are normalized to UTC; `FACT_EVENTS` preserves `raw_timestamp` and `raw_timezone` for full auditability.
