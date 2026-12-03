-- ============================================================================
-- Project 28: Website Traffic and User Behaviour Analysis
-- Script 04: Oracle Reporting Views for Power BI Consumption
-- ============================================================================

-- View 1: Daily Traffic, Bounce, and Conversion KPIs
CREATE OR REPLACE VIEW vw_traffic_kpi_daily AS
SELECT
    dd.date_key,
    dd.full_date,
    dd.year_num,
    dd.month_num,
    dd.month_name,
    dd.day_name,
    dd.is_weekend,
    dts.channel_group,
    dts.source_name,
    dts.medium_name,
    fs.device_type,
    fs.country,
    COUNT(*)                        AS total_sessions,
    COUNT(DISTINCT fs.user_key)     AS unique_users,
    SUM(fs.page_view_count)         AS total_page_views,
    SUM(fs.is_bounce)               AS bounce_sessions,
    SUM(fs.session_duration_sec)    AS total_duration_sec,
    SUM(fs.funnel_step_1_visit)     AS funnel_visits,
    SUM(fs.funnel_step_2_product)   AS funnel_product_views,
    SUM(fs.funnel_step_3_cart)      AS funnel_add_to_carts,
    SUM(fs.funnel_step_4_checkout)  AS funnel_checkouts,
    SUM(fs.funnel_step_5_purchase)  AS funnel_purchases,
    SUM(fs.revenue_usd)             AS total_revenue_usd
FROM fact_sessions fs
JOIN dim_date dd             ON fs.date_key = dd.date_key
JOIN dim_traffic_sources dts ON fs.source_key = dts.source_key
GROUP BY
    dd.date_key, dd.full_date, dd.year_num, dd.month_num, dd.month_name,
    dd.day_name, dd.is_weekend, dts.channel_group, dts.source_name,
    dts.medium_name, fs.device_type, fs.country;

-- View 2: Sequential Conversion Funnel Summary (derived directly from FACT_EVENTS)
CREATE OR REPLACE VIEW vw_conversion_funnel AS
WITH stage_visit AS (
    SELECT session_id FROM fact_sessions
),
stage_product AS (
    SELECT fe.session_id, MIN(fe.session_event_seq) AS seq_product
    FROM fact_events fe
    JOIN dim_pages dp ON fe.page_key = dp.page_key
    WHERE dp.page_path IN ('/products', '/product-detail', '/pricing')
    GROUP BY fe.session_id
),
stage_cart AS (
    SELECT fe.session_id, MIN(fe.session_event_seq) AS seq_cart
    FROM fact_events fe
    JOIN dim_pages dp ON fe.page_key = dp.page_key
    JOIN stage_product sp ON fe.session_id = sp.session_id
    WHERE (fe.event_type = 'add_to_cart' OR dp.page_path = '/cart')
      AND fe.session_event_seq >= sp.seq_product
    GROUP BY fe.session_id
),
stage_checkout AS (
    SELECT fe.session_id, MIN(fe.session_event_seq) AS seq_checkout
    FROM fact_events fe
    JOIN dim_pages dp ON fe.page_key = dp.page_key
    JOIN stage_cart sc ON fe.session_id = sc.session_id
    WHERE (fe.event_type = 'begin_checkout' OR dp.page_path = '/checkout')
      AND fe.session_event_seq >= sc.seq_cart
    GROUP BY fe.session_id
),
stage_purchase AS (
    SELECT fe.session_id, MIN(fe.session_event_seq) AS seq_purchase
    FROM fact_events fe
    JOIN dim_pages dp ON fe.page_key = dp.page_key
    JOIN stage_checkout sch ON fe.session_id = sch.session_id
    WHERE (fe.event_type = 'purchase' OR dp.page_path = '/order-confirmation')
      AND fe.session_event_seq >= sch.seq_checkout
    GROUP BY fe.session_id
),
funnel_unpivoted AS (
    SELECT 1 AS step_order, '1. Site Visit'        AS stage_name, COUNT(*) AS sessions FROM stage_visit
    UNION ALL
    SELECT 2 AS step_order, '2. Product Viewed'    AS stage_name, COUNT(*) AS sessions FROM stage_product
    UNION ALL
    SELECT 3 AS step_order, '3. Added to Cart'     AS stage_name, COUNT(*) AS sessions FROM stage_cart
    UNION ALL
    SELECT 4 AS step_order, '4. Checkout Started'  AS stage_name, COUNT(*) AS sessions FROM stage_checkout
    UNION ALL
    SELECT 5 AS step_order, '5. Purchase Complete' AS stage_name, COUNT(*) AS sessions FROM stage_purchase
)
SELECT
    step_order,
    stage_name,
    sessions,
    ROUND(sessions * 100.0 / NULLIF(FIRST_VALUE(sessions) OVER (ORDER BY step_order), 0), 2) AS pct_of_visits,
    ROUND(
        (LAG(sessions) OVER (ORDER BY step_order) - sessions) * 100.0
        / NULLIF(LAG(sessions) OVER (ORDER BY step_order), 0),
        2
    ) AS step_dropoff_pct
FROM funnel_unpivoted;

-- View 3: Page-Level Engagement & Landing Bounce View
CREATE OR REPLACE VIEW vw_top_pages AS
SELECT
    dp.page_key,
    dp.page_path,
    dp.page_category,
    dp.funnel_stage_order,
    COUNT(CASE WHEN fe.event_type = 'page_view' THEN 1 END) AS total_page_views,
    COUNT(DISTINCT fe.session_id)                           AS unique_sessions,
    COUNT(DISTINCT fe.user_key)                             AS unique_visitors,
    (SELECT COUNT(*) FROM fact_sessions fs WHERE fs.entry_page_key = dp.page_key) AS entry_sessions,
    (SELECT COUNT(*) FROM fact_sessions fs WHERE fs.entry_page_key = dp.page_key AND fs.is_bounce = 1) AS landing_bounces,
    (SELECT COUNT(*) FROM fact_sessions fs WHERE fs.exit_page_key  = dp.page_key) AS exit_sessions
FROM dim_pages dp
LEFT JOIN fact_events fe ON dp.page_key = fe.page_key
GROUP BY dp.page_key, dp.page_path, dp.page_category, dp.funnel_stage_order;

-- View 4: Traffic Source Performance View
CREATE OR REPLACE VIEW vw_source_performance AS
SELECT
    dts.source_key,
    dts.channel_group,
    dts.source_name,
    dts.medium_name,
    COUNT(fs.session_id)                                                        AS total_sessions,
    COUNT(DISTINCT fs.user_key)                                                 AS unique_users,
    SUM(fs.is_bounce)                                                           AS bounce_sessions,
    ROUND(SUM(fs.is_bounce) * 100.0 / NULLIF(COUNT(fs.session_id), 0), 2)       AS bounce_rate_pct,
    ROUND(AVG(fs.session_duration_sec), 2)                                      AS avg_duration_sec,
    SUM(fs.funnel_step_5_purchase)                                              AS purchases,
    ROUND(SUM(fs.funnel_step_5_purchase) * 100.0 / NULLIF(COUNT(fs.session_id), 0), 2) AS conversion_rate_pct,
    ROUND(SUM(fs.revenue_usd), 2)                                               AS revenue_usd
FROM dim_traffic_sources dts
LEFT JOIN fact_sessions fs ON dts.source_key = fs.source_key
GROUP BY dts.source_key, dts.channel_group, dts.source_name, dts.medium_name;

-- View 5: Hourly Traffic Distribution (UTC)
CREATE OR REPLACE VIEW vw_hourly_traffic AS
SELECT
    session_start_hour_utc AS hour_utc,
    device_type,
    COUNT(*)               AS sessions,
    SUM(is_bounce)         AS bounce_sessions,
    SUM(funnel_step_5_purchase) AS purchases,
    ROUND(SUM(revenue_usd), 2)  AS revenue_usd
FROM fact_sessions
GROUP BY session_start_hour_utc, device_type;
