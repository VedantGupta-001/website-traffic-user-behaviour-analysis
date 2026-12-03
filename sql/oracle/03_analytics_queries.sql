-- ============================================================================
-- Project 28: Website Traffic and User Behaviour Analysis
-- Script 03: Oracle Analytical Queries (Bounce Rate, Funnel, Top Pages,
--            Traffic Sources, and SQL Window-Function Sessionisation Check)
-- ============================================================================

-- 1. Executive Traffic & Bounce KPIs
SELECT
    COUNT(*)                                                              AS total_sessions,
    COUNT(DISTINCT user_key)                                              AS unique_users,
    SUM(page_view_count)                                                  AS total_page_views,
    SUM(is_bounce)                                                        AS bounce_sessions,
    ROUND(SUM(is_bounce) * 100.0 / NULLIF(COUNT(*), 0), 2)                AS bounce_rate_pct,
    ROUND(AVG(session_duration_sec), 2)                                   AS avg_session_duration_sec,
    SUM(funnel_step_5_purchase)                                           AS total_conversions,
    ROUND(SUM(funnel_step_5_purchase) * 100.0 / NULLIF(COUNT(*), 0), 2)   AS conversion_rate_pct,
    ROUND(SUM(revenue_usd), 2)                                            AS total_revenue_usd
FROM fact_sessions;

-- 2. Strict Sequential Conversion Funnel (Calculated Directly from FACT_EVENTS)
--    Uses chained CTEs so each stage requires occurring at/after the prior stage
--    within the same session (identical to Python _compute_sequential_funnel).
WITH stage_visit AS (
    SELECT session_id
    FROM fact_sessions
),
stage_product AS (
    SELECT
        fe.session_id,
        MIN(fe.session_event_seq) AS seq_product
    FROM fact_events fe
    JOIN dim_pages dp ON fe.page_key = dp.page_key
    WHERE dp.page_path IN ('/products', '/product-detail', '/pricing')
    GROUP BY fe.session_id
),
stage_cart AS (
    SELECT
        fe.session_id,
        MIN(fe.session_event_seq) AS seq_cart
    FROM fact_events fe
    JOIN dim_pages dp ON fe.page_key = dp.page_key
    JOIN stage_product sp ON fe.session_id = sp.session_id
    WHERE (fe.event_type = 'add_to_cart' OR dp.page_path = '/cart')
      AND fe.session_event_seq >= sp.seq_product
    GROUP BY fe.session_id
),
stage_checkout AS (
    SELECT
        fe.session_id,
        MIN(fe.session_event_seq) AS seq_checkout
    FROM fact_events fe
    JOIN dim_pages dp ON fe.page_key = dp.page_key
    JOIN stage_cart sc ON fe.session_id = sc.session_id
    WHERE (fe.event_type = 'begin_checkout' OR dp.page_path = '/checkout')
      AND fe.session_event_seq >= sc.seq_cart
    GROUP BY fe.session_id
),
stage_purchase AS (
    SELECT
        fe.session_id,
        MIN(fe.session_event_seq) AS seq_purchase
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
FROM funnel_unpivoted
ORDER BY step_order;

-- 3. Top 10 Pages by Views, Unique Sessions & Landing Bounce Rate
WITH page_views_agg AS (
    SELECT
        dp.page_key,
        dp.page_path,
        dp.page_category,
        COUNT(*)                         AS total_page_views,
        COUNT(DISTINCT fe.session_id)    AS unique_sessions,
        COUNT(DISTINCT fe.user_key)      AS unique_visitors
    FROM fact_events fe
    JOIN dim_pages dp ON fe.page_key = dp.page_key
    WHERE fe.event_type = 'page_view'
    GROUP BY dp.page_key, dp.page_path, dp.page_category
),
landing_agg AS (
    SELECT
        entry_page_key AS page_key,
        COUNT(*)       AS entry_sessions,
        SUM(is_bounce) AS bounce_sessions
    FROM fact_sessions
    GROUP BY entry_page_key
),
exit_agg AS (
    SELECT
        exit_page_key AS page_key,
        COUNT(*)      AS exit_sessions
    FROM fact_sessions
    GROUP BY exit_page_key
)
SELECT
    p.page_path,
    p.page_category,
    p.total_page_views,
    p.unique_sessions,
    p.unique_visitors,
    NVL(l.entry_sessions, 0)  AS entry_sessions,
    NVL(x.exit_sessions, 0)   AS exit_sessions,
    ROUND(NVL(l.bounce_sessions, 0) * 100.0 / NULLIF(l.entry_sessions, 0), 2) AS landing_bounce_rate_pct
FROM page_views_agg p
LEFT JOIN landing_agg l ON p.page_key = l.page_key
LEFT JOIN exit_agg    x ON p.page_key = x.page_key
ORDER BY p.total_page_views DESC
FETCH FIRST 10 ROWS ONLY;

-- 4. Traffic Source & Channel Performance (Bounce + Conversion + Revenue)
SELECT
    dts.channel_group,
    dts.source_name,
    dts.medium_name,
    COUNT(*)                                                              AS sessions,
    COUNT(DISTINCT fs.user_key)                                           AS unique_users,
    SUM(fs.is_bounce)                                                     AS bounce_sessions,
    ROUND(SUM(fs.is_bounce) * 100.0 / NULLIF(COUNT(*), 0), 2)             AS bounce_rate_pct,
    ROUND(AVG(fs.session_duration_sec), 1)                                AS avg_duration_sec,
    SUM(fs.funnel_step_5_purchase)                                        AS purchases,
    ROUND(SUM(fs.funnel_step_5_purchase) * 100.0 / NULLIF(COUNT(*), 0), 2) AS conversion_rate_pct,
    ROUND(SUM(fs.revenue_usd), 2)                                         AS revenue_usd
FROM fact_sessions fs
JOIN dim_traffic_sources dts ON fs.source_key = dts.source_key
GROUP BY dts.channel_group, dts.source_name, dts.medium_name
ORDER BY sessions DESC;

-- 5. SQL Sessionisation Cross-Check via LAG() Window Function (30-min rule)
--    Uses exact UTC interval subtraction (no DATE truncation or float rounding).
--    Events <= 1800.000000s apart stay in the same session; > 1800s start a new session.
WITH event_gaps AS (
    SELECT
        user_key,
        SYS_EXTRACT_UTC(event_ts_utc) AS ts_utc,
        LAG(SYS_EXTRACT_UTC(event_ts_utc)) OVER (
            PARTITION BY user_key
            ORDER BY SYS_EXTRACT_UTC(event_ts_utc), event_id
        ) AS prev_ts_utc
    FROM fact_events
),
event_intervals AS (
    SELECT
        user_key,
        ts_utc,
        prev_ts_utc,
        (ts_utc - prev_ts_utc) AS gap_interval
    FROM event_gaps
),
session_starts AS (
    SELECT
        CASE
            WHEN prev_ts_utc IS NULL THEN 1
            WHEN (
                EXTRACT(DAY FROM gap_interval) * 86400
                + EXTRACT(HOUR FROM gap_interval) * 3600
                + EXTRACT(MINUTE FROM gap_interval) * 60
                + EXTRACT(SECOND FROM gap_interval)
            ) > 1800 THEN 1
            ELSE 0
        END AS is_new_session
    FROM event_intervals
)
SELECT
    NVL(SUM(is_new_session), 0)            AS sql_recomputed_sessions,
    (SELECT COUNT(*) FROM fact_sessions)   AS python_fact_sessions
FROM session_starts;
