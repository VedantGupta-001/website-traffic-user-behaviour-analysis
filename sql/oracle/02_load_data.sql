-- ============================================================================
-- Project 28: Website Traffic and User Behaviour Analysis
-- Script 02: Oracle Data Loading via External Tables / SQL*Loader Guide
-- ============================================================================
-- Option A: Load processed CSVs from data/processed/ using Oracle External Tables
-- (Replace '/path/to/data/processed' with your Oracle server directory path).

-- Create Oracle Directory object pointing to processed CSV folder
-- CREATE OR REPLACE DIRECTORY web_analytics_dir AS '/opt/oracle/data/processed';
-- GRANT READ, WRITE ON DIRECTORY web_analytics_dir TO your_schema_user;

-- Example External Table for FACT_SESSIONS (repeat pattern for dimensions & events)
/*
CREATE TABLE ext_fact_sessions (
    session_id              VARCHAR2(80),
    user_key                NUMBER(10),
    date_key                NUMBER(8),
    source_key              NUMBER(10),
    entry_page_key          NUMBER(10),
    exit_page_key           NUMBER(10),
    device_type             VARCHAR2(30),
    country                 VARCHAR2(10),
    session_start_utc       VARCHAR2(30),
    session_end_utc         VARCHAR2(30),
    session_start_hour_utc  NUMBER(2),
    session_duration_sec    NUMBER(10),
    event_count             NUMBER(6),
    page_view_count         NUMBER(6),
    unique_pages_viewed     NUMBER(6),
    is_bounce               NUMBER(1),
    funnel_step_1_visit     NUMBER(1),
    funnel_step_2_product   NUMBER(1),
    funnel_step_3_cart      NUMBER(1),
    funnel_step_4_checkout  NUMBER(1),
    funnel_step_5_purchase  NUMBER(1),
    revenue_usd             NUMBER(12, 2)
)
ORGANIZATION EXTERNAL (
    TYPE ORACLE_LOADER
    DEFAULT DIRECTORY web_analytics_dir
    ACCESS PARAMETERS (
        RECORDS DELIMITED BY NEWLINE
        SKIP 1
        FIELDS TERMINATED BY ',' OPTIONALLY ENCLOSED BY '"'
        MISSING FIELD VALUES ARE NULL
    )
    LOCATION ('fact_sessions.csv')
)
REJECT LIMIT UNLIMITED;

INSERT /*+ APPEND */ INTO fact_sessions
SELECT
    session_id, user_key, date_key, source_key, entry_page_key, exit_page_key,
    device_type, country,
    TO_TIMESTAMP_TZ(session_start_utc, 'YYYY-MM-DD"T"HH24:MI:SS.FF6"Z"'),
    TO_TIMESTAMP_TZ(session_end_utc,   'YYYY-MM-DD"T"HH24:MI:SS.FF6"Z"'),
    session_start_hour_utc, session_duration_sec, event_count, page_view_count,
    unique_pages_viewed, is_bounce, funnel_step_1_visit, funnel_step_2_product,
    funnel_step_3_cart, funnel_step_4_checkout, funnel_step_5_purchase, revenue_usd
FROM ext_fact_sessions;
COMMIT;
*/

-- ============================================================================
-- Option B: SQL*Loader Control File Templates (run via sqlldr CLI)
--   sqlldr userid=user/pass@db control=dim_date.ctl direct=true
--   sqlldr userid=user/pass@db control=dim_pages.ctl direct=true
--   sqlldr userid=user/pass@db control=dim_traffic_sources.ctl direct=true
--   sqlldr userid=user/pass@db control=dim_users.ctl direct=true
--   sqlldr userid=user/pass@db control=fact_sessions.ctl direct=true
--   sqlldr userid=user/pass@db control=fact_events.ctl direct=true
-- ============================================================================

-- Sample SQL*Loader .ctl for FACT_EVENTS (handles ISO-8601 UTC timestamp):
/*
OPTIONS (SKIP=1, DIRECT=TRUE)
LOAD DATA
INFILE 'data/processed/fact_events.csv'
BADFILE 'fact_events.bad'
DISCARDFILE 'fact_events.dsc'
TRUNCATE INTO TABLE fact_events
FIELDS TERMINATED BY ',' OPTIONALLY ENCLOSED BY '"'
TRAILING NULLCOLS
(
    event_id,
    session_id,
    user_key,
    date_key,
    page_key,
    source_key,
    event_ts_utc       "TO_TIMESTAMP_TZ(:event_ts_utc, 'YYYY-MM-DD\"T\"HH24:MI:SS.FF6\"Z\"')",
    raw_timestamp,
    raw_timezone,
    event_type,
    session_event_seq,
    device_type,
    country,
    revenue_usd
)
*/

-- Post-load reconciliation check (verify row counts match Python pipeline_summary.json):
SELECT 'DIM_DATE'            AS table_name, COUNT(*) AS row_count FROM dim_date
UNION ALL
SELECT 'DIM_PAGES'           AS table_name, COUNT(*) AS row_count FROM dim_pages
UNION ALL
SELECT 'DIM_TRAFFIC_SOURCES' AS table_name, COUNT(*) AS row_count FROM dim_traffic_sources
UNION ALL
SELECT 'DIM_USERS'           AS table_name, COUNT(*) AS row_count FROM dim_users
UNION ALL
SELECT 'FACT_SESSIONS'       AS table_name, COUNT(*) AS row_count FROM fact_sessions
UNION ALL
SELECT 'FACT_EVENTS'         AS table_name, COUNT(*) AS row_count FROM fact_events;
