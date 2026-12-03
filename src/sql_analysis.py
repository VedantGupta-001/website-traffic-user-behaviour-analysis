"""Execute analytical SQL queries against SQLite (mirroring Oracle SQL logic).

Verifies bounce rate, conversion funnel (both session-level and reconstructed from
raw event sequences), top pages, traffic sources, and LAG() sessionisation parity.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from src.config import PROCESSED_DATA_DIR, SQLITE_DB_FILE


def run_sql_analytics(db_path: Path = SQLITE_DB_FILE) -> dict[str, Any]:
    """Run all core SQL queries against the populated SQLite star-schema database."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        kpis = dict(
            conn.execute(
                """
                SELECT
                    COUNT(*) AS total_sessions,
                    COUNT(DISTINCT user_key) AS unique_users,
                    SUM(page_view_count) AS total_page_views,
                    SUM(is_bounce) AS bounce_sessions,
                    ROUND(SUM(is_bounce) * 100.0 / NULLIF(COUNT(*), 0), 2) AS bounce_rate_pct,
                    ROUND(AVG(session_duration_sec), 2) AS avg_session_duration_sec,
                    SUM(funnel_step_5_purchase) AS total_conversions,
                    ROUND(SUM(funnel_step_5_purchase) * 100.0 / NULLIF(COUNT(*), 0), 2) AS conversion_rate_pct,
                    ROUND(SUM(revenue_usd), 2) AS total_revenue_usd
                FROM fact_sessions;
                """
            ).fetchone()
        )

        # Reconstruct strict sequential funnel directly from fact_events using chained CTEs
        funnel_rows = [
            dict(r)
            for r in conn.execute(
                """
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
                    SELECT 1 AS step_order, '1. Site Visit' AS stage_name, COUNT(*) AS sessions FROM stage_visit
                    UNION ALL
                    SELECT 2 AS step_order, '2. Product Viewed' AS stage_name, COUNT(*) AS sessions FROM stage_product
                    UNION ALL
                    SELECT 3 AS step_order, '3. Added to Cart' AS stage_name, COUNT(*) AS sessions FROM stage_cart
                    UNION ALL
                    SELECT 4 AS step_order, '4. Checkout Started' AS stage_name, COUNT(*) AS sessions FROM stage_checkout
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
                """
            ).fetchall()
        ]

        top_pages = [
            dict(r)
            for r in conn.execute(
                """
                WITH page_views_agg AS (
                    SELECT
                        dp.page_key,
                        dp.page_path,
                        dp.page_category,
                        COUNT(*) AS total_page_views,
                        COUNT(DISTINCT fe.session_id) AS unique_sessions,
                        COUNT(DISTINCT fe.user_key) AS unique_visitors
                    FROM fact_events fe
                    JOIN dim_pages dp ON fe.page_key = dp.page_key
                    WHERE fe.event_type = 'page_view'
                    GROUP BY dp.page_key, dp.page_path, dp.page_category
                ),
                landing_agg AS (
                    SELECT entry_page_key AS page_key, COUNT(*) AS entry_sessions, SUM(is_bounce) AS bounce_sessions
                    FROM fact_sessions
                    GROUP BY entry_page_key
                ),
                exit_agg AS (
                    SELECT exit_page_key AS page_key, COUNT(*) AS exit_sessions
                    FROM fact_sessions
                    GROUP BY exit_page_key
                )
                SELECT
                    p.page_path,
                    p.page_category,
                    p.total_page_views,
                    p.unique_sessions,
                    p.unique_visitors,
                    COALESCE(l.entry_sessions, 0) AS entry_sessions,
                    COALESCE(x.exit_sessions, 0) AS exit_sessions,
                    ROUND(COALESCE(l.bounce_sessions, 0) * 100.0 / NULLIF(l.entry_sessions, 0), 2) AS landing_bounce_rate_pct
                FROM page_views_agg p
                LEFT JOIN landing_agg l ON p.page_key = l.page_key
                LEFT JOIN exit_agg x ON p.page_key = x.page_key
                ORDER BY p.total_page_views DESC
                LIMIT 10;
                """
            ).fetchall()
        ]

        traffic_sources = [
            dict(r)
            for r in conn.execute(
                """
                SELECT
                    dts.channel_group,
                    dts.source_name,
                    dts.medium_name,
                    COUNT(*) AS sessions,
                    COUNT(DISTINCT fs.user_key) AS unique_users,
                    SUM(fs.is_bounce) AS bounce_sessions,
                    ROUND(SUM(fs.is_bounce) * 100.0 / NULLIF(COUNT(*), 0), 2) AS bounce_rate_pct,
                    ROUND(AVG(fs.session_duration_sec), 1) AS avg_duration_sec,
                    SUM(fs.funnel_step_5_purchase) AS purchases,
                    ROUND(SUM(fs.funnel_step_5_purchase) * 100.0 / NULLIF(COUNT(*), 0), 2) AS conversion_rate_pct,
                    ROUND(SUM(fs.revenue_usd), 2) AS revenue_usd
                FROM fact_sessions fs
                JOIN dim_traffic_sources dts ON fs.source_key = dts.source_key
                GROUP BY dts.channel_group, dts.source_name, dts.medium_name
                ORDER BY sessions DESC;
                """
            ).fetchall()
        ]

        devices = [
            dict(r)
            for r in conn.execute(
                """
                SELECT
                    device_type,
                    COUNT(*) AS sessions,
                    ROUND(SUM(is_bounce) * 100.0 / NULLIF(COUNT(*), 0), 2) AS bounce_rate_pct,
                    SUM(funnel_step_5_purchase) AS purchases,
                    ROUND(SUM(funnel_step_5_purchase) * 100.0 / NULLIF(COUNT(*), 0), 2) AS conversion_rate_pct,
                    ROUND(SUM(revenue_usd), 2) AS revenue_usd
                FROM fact_sessions
                GROUP BY device_type
                ORDER BY sessions DESC;
                """
            ).fetchall()
        ]

        hourly_utc = [
            dict(r)
            for r in conn.execute(
                """
                SELECT
                    session_start_hour_utc AS hour_utc,
                    COUNT(*) AS sessions,
                    SUM(funnel_step_5_purchase) AS purchases
                FROM fact_sessions
                GROUP BY session_start_hour_utc
                ORDER BY hour_utc;
                """
            ).fetchall()
        ]

        session_parity = dict(
            conn.execute(
                """
                WITH event_microseconds AS (
                    SELECT
                        user_key,
                        event_id,
                        event_ts_utc,
                        (unixepoch(event_ts_utc) * 1000000 + CAST(substr(event_ts_utc, 21, 6) AS INTEGER)) AS ts_us
                    FROM fact_events
                ),
                event_gaps AS (
                    SELECT
                        user_key,
                        ts_us,
                        LAG(ts_us) OVER (PARTITION BY user_key ORDER BY event_ts_utc, event_id) AS prev_ts_us
                    FROM event_microseconds
                ),
                session_starts AS (
                    SELECT
                        CASE
                            WHEN prev_ts_us IS NULL THEN 1
                            WHEN (ts_us - prev_ts_us) > 1800000000 THEN 1
                            ELSE 0
                        END AS is_new_session
                    FROM event_gaps
                )
                SELECT
                    COALESCE(SUM(is_new_session), 0) AS sql_recomputed_sessions,
                    (SELECT COUNT(*) FROM fact_sessions) AS python_fact_sessions
                FROM session_starts;
                """
            ).fetchone()
        )

        return {
            "kpis": kpis,
            "funnel": funnel_rows,
            "top_pages": top_pages,
            "traffic_sources": traffic_sources,
            "devices": devices,
            "hourly_utc": hourly_utc,
            "session_parity": session_parity,
        }
    finally:
        conn.close()


if __name__ == "__main__":
    results = run_sql_analytics()
    out_file = PROCESSED_DATA_DIR / "sql_analytics_results.json"
    out_file.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(json.dumps(results, indent=2))
