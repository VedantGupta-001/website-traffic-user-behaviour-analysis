-- ============================================================================
-- Project 28: Website Traffic and User Behaviour Analysis
-- Script 01: Oracle Star-Schema DDL (Tables, Constraints, Indexes)
-- Target RDBMS: Oracle Database 19c / 21c+
-- ============================================================================

-- Drop tables in dependency order for idempotent re-runs
BEGIN
    FOR t IN (
        SELECT table_name FROM user_tables
        WHERE table_name IN (
            'FACT_EVENTS', 'FACT_SESSIONS',
            'DIM_USERS', 'DIM_TRAFFIC_SOURCES', 'DIM_PAGES', 'DIM_DATE'
        )
    ) LOOP
        EXECUTE IMMEDIATE 'DROP TABLE ' || t.table_name || ' CASCADE CONSTRAINTS PURGE';
    END LOOP;
END;
/

-- 1. Dimension: Date (UTC Reporting Calendar)
CREATE TABLE dim_date (
    date_key      NUMBER(8)     PRIMARY KEY,
    full_date     DATE          NOT NULL,
    year_num      NUMBER(4)     NOT NULL,
    quarter_num   NUMBER(1)     NOT NULL CHECK (quarter_num BETWEEN 1 AND 4),
    month_num     NUMBER(2)     NOT NULL CHECK (month_num BETWEEN 1 AND 12),
    month_name    VARCHAR2(15)  NOT NULL,
    day_of_month  NUMBER(2)     NOT NULL CHECK (day_of_month BETWEEN 1 AND 31),
    day_of_week   NUMBER(1)     NOT NULL CHECK (day_of_week BETWEEN 1 AND 7),
    day_name      VARCHAR2(15)  NOT NULL,
    is_weekend    NUMBER(1)     NOT NULL CHECK (is_weekend IN (0, 1))
);

-- 2. Dimension: Normalized Pages & Funnel Stage Mapping
CREATE TABLE dim_pages (
    page_key            NUMBER(10)     PRIMARY KEY,
    page_path           VARCHAR2(255)  NOT NULL UNIQUE,
    page_category       VARCHAR2(50)   NOT NULL,
    funnel_stage_order  NUMBER(2)      NOT NULL CHECK (funnel_stage_order >= 0)
);

-- 3. Dimension: Traffic Sources & Marketing Channels
CREATE TABLE dim_traffic_sources (
    source_key     NUMBER(10)     PRIMARY KEY,
    source_name    VARCHAR2(100)  NOT NULL,
    medium_name    VARCHAR2(100)  NOT NULL,
    channel_group  VARCHAR2(50)   NOT NULL,
    CONSTRAINT uq_source_medium UNIQUE (source_name, medium_name)
);

-- 4. Dimension: Users
CREATE TABLE dim_users (
    user_key         NUMBER(10)     PRIMARY KEY,
    user_id          VARCHAR2(64)   NOT NULL UNIQUE,
    first_seen_utc   TIMESTAMP(6) WITH TIME ZONE NOT NULL,
    primary_country  VARCHAR2(10)   NOT NULL,
    primary_device   VARCHAR2(30)   NOT NULL,
    user_timezone    VARCHAR2(16)   NOT NULL
);

-- 5. Fact: Sessions (Grain: 1 row per clean 30-min inactivity human session)
CREATE TABLE fact_sessions (
    session_id              VARCHAR2(80)   PRIMARY KEY,
    user_key                NUMBER(10)     NOT NULL REFERENCES dim_users(user_key),
    date_key                NUMBER(8)      NOT NULL REFERENCES dim_date(date_key),
    source_key              NUMBER(10)     NOT NULL REFERENCES dim_traffic_sources(source_key),
    entry_page_key          NUMBER(10)     NOT NULL REFERENCES dim_pages(page_key),
    exit_page_key           NUMBER(10)     NOT NULL REFERENCES dim_pages(page_key),
    device_type             VARCHAR2(30)   NOT NULL,
    country                 VARCHAR2(10)   NOT NULL,
    session_start_utc       TIMESTAMP(6) WITH TIME ZONE NOT NULL,
    session_end_utc         TIMESTAMP(6) WITH TIME ZONE NOT NULL,
    session_start_hour_utc  NUMBER(2)      NOT NULL CHECK (session_start_hour_utc BETWEEN 0 AND 23),
    session_duration_sec    NUMBER(10)     NOT NULL CHECK (session_duration_sec >= 0),
    event_count             NUMBER(6)      NOT NULL CHECK (event_count >= 1),
    page_view_count         NUMBER(6)      NOT NULL CHECK (page_view_count >= 0),
    unique_pages_viewed     NUMBER(6)      NOT NULL CHECK (unique_pages_viewed >= 1),
    is_bounce               NUMBER(1)      NOT NULL CHECK (is_bounce IN (0, 1)),
    funnel_step_1_visit     NUMBER(1)      NOT NULL CHECK (funnel_step_1_visit IN (0, 1)),
    funnel_step_2_product   NUMBER(1)      NOT NULL CHECK (funnel_step_2_product IN (0, 1)),
    funnel_step_3_cart      NUMBER(1)      NOT NULL CHECK (funnel_step_3_cart IN (0, 1)),
    funnel_step_4_checkout  NUMBER(1)      NOT NULL CHECK (funnel_step_4_checkout IN (0, 1)),
    funnel_step_5_purchase  NUMBER(1)      NOT NULL CHECK (funnel_step_5_purchase IN (0, 1)),
    revenue_usd             NUMBER(12, 2)  DEFAULT 0 NOT NULL CHECK (revenue_usd >= 0)
);

-- 6. Fact: Events (Grain: 1 row per clean human interaction event)
CREATE TABLE fact_events (
    event_id           VARCHAR2(64)   PRIMARY KEY,
    session_id         VARCHAR2(80)   NOT NULL REFERENCES fact_sessions(session_id),
    user_key           NUMBER(10)     NOT NULL REFERENCES dim_users(user_key),
    date_key           NUMBER(8)      NOT NULL REFERENCES dim_date(date_key),
    page_key           NUMBER(10)     NOT NULL REFERENCES dim_pages(page_key),
    source_key         NUMBER(10)     NOT NULL REFERENCES dim_traffic_sources(source_key),
    event_ts_utc       TIMESTAMP(6) WITH TIME ZONE NOT NULL,
    raw_timestamp      VARCHAR2(64)   NOT NULL,
    raw_timezone       VARCHAR2(16)   NOT NULL,
    event_type         VARCHAR2(30)   NOT NULL CHECK (event_type IN ('page_view', 'add_to_cart', 'begin_checkout', 'purchase')),
    session_event_seq  NUMBER(6)      NOT NULL CHECK (session_event_seq >= 1),
    device_type        VARCHAR2(30)   NOT NULL,
    country            VARCHAR2(10)   NOT NULL,
    revenue_usd        NUMBER(12, 2)  DEFAULT 0 NOT NULL CHECK (revenue_usd >= 0)
);

-- Indexes for analytical queries and Power BI DirectQuery / import refreshes
CREATE INDEX idx_fact_sessions_date   ON fact_sessions(date_key);
CREATE INDEX idx_fact_sessions_source ON fact_sessions(source_key);
CREATE INDEX idx_fact_sessions_entry  ON fact_sessions(entry_page_key);
CREATE INDEX idx_fact_sessions_user   ON fact_sessions(user_key);

CREATE INDEX idx_fact_events_session  ON fact_events(session_id, session_event_seq);
CREATE INDEX idx_fact_events_page     ON fact_events(page_key);
CREATE INDEX idx_fact_events_user_ts  ON fact_events(user_key, event_ts_utc);
