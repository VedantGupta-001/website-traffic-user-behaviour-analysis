"""Automated test suite for Project 28: Website Traffic & User Behaviour Analysis.

Covers all Key Test Cases (bot traffic, single-page sessions, timezone differences),
edge-case data quality rules, subsecond 30-min session boundaries, out-of-order
funnel event sequences, manual verification, and Python-vs-SQL parity.
"""

from __future__ import annotations

import csv
import tempfile
import unittest
from pathlib import Path

from src.clean_and_sessionise import normalize_page_path, parse_to_utc, run_pipeline
from src.config import MANUAL_SAMPLE_FILE, PROCESSED_DATA_DIR, RAW_EVENTS_FILE, SQLITE_DB_FILE
from src.sql_analysis import run_sql_analytics

RAW_HEADER = [
    "event_id",
    "user_id",
    "event_timestamp",
    "user_timezone",
    "page_path",
    "event_type",
    "traffic_source",
    "traffic_medium",
    "device_type",
    "country",
    "user_agent",
    "revenue_usd",
]

HUMAN_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/126.0.0.0"


def _write_temp_raw_csv(tmp_dir: Path, rows: list[list[str]]) -> Path:
    path = tmp_dir / "raw.csv"
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(RAW_HEADER)
        writer.writerows(rows)
    return path


class TestProject28WebAnalytics(unittest.TestCase):
    def test_url_and_timezone_normalization(self) -> None:
        self.assertEqual(normalize_page_path(" /Products/?utm_source=google "), "/products")
        self.assertEqual(normalize_page_path("/"), "/")
        self.assertEqual(normalize_page_path("pricing/"), "/pricing")

        dt_ist, conv_ist = parse_to_utc("2026-10-11T05:25:00+05:30")
        dt_est, conv_est = parse_to_utc("2026-10-10T18:55:00-05:00")
        dt_utc, conv_utc = parse_to_utc("2026-10-10T23:55:00Z")
        self.assertEqual(dt_ist, dt_est)
        self.assertEqual(dt_ist, dt_utc)
        self.assertTrue(conv_ist)
        self.assertTrue(conv_est)
        self.assertFalse(conv_utc)

        # Naive timestamp falls back to declared user_timezone
        dt_naive, conv_naive = parse_to_utc("2026-10-11 05:25:00", "+05:30")
        self.assertEqual(dt_naive, dt_utc)
        self.assertTrue(conv_naive)

        # Malformed timestamps return None
        self.assertIsNone(parse_to_utc(""))
        self.assertIsNone(parse_to_utc("not-a-timestamp"))
        self.assertIsNone(parse_to_utc("2026-13-45T99:00:00Z"))

    def test_bot_user_agent_and_burst_boundaries(self) -> None:
        rows = [
            # Human 1: 11 events in 9 seconds (below threshold 12 -> retained as 1 session)
            *[
                [
                    f"EH_{i}",
                    "U_HUMAN_FAST",
                    f"2026-10-10T10:00:0{i}.000Z",
                    "+00:00",
                    "/products",
                    "page_view",
                    "google",
                    "organic",
                    "Desktop",
                    "US",
                    HUMAN_UA,
                    "0.00",
                ]
                for i in range(10)
            ],
            ["EH_10", "U_HUMAN_FAST", "2026-10-10T10:00:09.500Z", "+00:00", "/cart", "page_view", "google", "organic", "Desktop", "US", HUMAN_UA, "0.00"],
            # Human 2: 12 events spread over 10.5 seconds (> 10s window -> retained)
            *[
                [
                    f"ES_{i}",
                    "U_HUMAN_SPREAD",
                    f"2026-10-10T12:00:{i:02d}.000Z",
                    "+00:00",
                    "/",
                    "page_view",
                    "direct",
                    "(none)",
                    "Desktop",
                    "US",
                    HUMAN_UA,
                    "0.00",
                ]
                for i in range(12)
            ],
            # UA bots
            ["EB_UA1", "U_BOT1", "2026-10-10T10:01:00Z", "+00:00", "/", "page_view", "direct", "(none)", "Desktop", "US", "Mozilla/5.0 (compatible; Googlebot/2.1)", "0.00"],
            ["EB_UA2", "U_BOT2", "2026-10-10T10:02:00Z", "+00:00", "/products", "page_view", "direct", "(none)", "Desktop", "US", "python-requests/2.31.0", "0.00"],
            # Behavioral burst bot: 12 events within 9.0 seconds (<= 10s -> rejected)
            *[
                [
                    f"EB_B{i}",
                    "U_BURST",
                    f"2026-10-10T11:00:0{i // 2}.{(i % 2) * 500:03d}Z",
                    "+00:00",
                    "/products",
                    "page_view",
                    "direct",
                    "(none)",
                    "Desktop",
                    "DE",
                    HUMAN_UA,
                    "0.00",
                ]
                for i in range(12)
            ],
        ]

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            raw_csv = _write_temp_raw_csv(tmp_dir, rows)
            summary = run_pipeline(raw_csv, tmp_dir / "out", tmp_dir / "test.db")
            self.assertEqual(summary["data_quality"]["rejected_bot_user_agent"], 2)
            self.assertEqual(summary["data_quality"]["rejected_bot_burst_traffic"], 12)
            self.assertEqual(summary["kpis"]["clean_events"], 23)
            self.assertEqual(summary["kpis"]["total_sessions"], 2)

    def test_data_quality_edge_cases(self) -> None:
        rows = [
            # Valid baseline event
            ["E1", "U1", "2026-10-10T10:00:00Z", "+00:00", "/", "page_view", "google", "organic", "Desktop", "US", HUMAN_UA, "0.00"],
            # Exact duplicate event_id
            ["E1", "U1", "2026-10-10T10:00:00Z", "+00:00", "/", "page_view", "google", "organic", "Desktop", "US", HUMAN_UA, "0.00"],
            # Missing user_id / missing event_id
            ["E2", "   ", "2026-10-10T10:01:00Z", "+00:00", "/", "page_view", "direct", "(none)", "Desktop", "US", HUMAN_UA, "0.00"],
            ["", "U1", "2026-10-10T10:01:00Z", "+00:00", "/", "page_view", "direct", "(none)", "Desktop", "US", HUMAN_UA, "0.00"],
            # Missing page_path
            ["E3", "U1", "2026-10-10T10:02:00Z", "+00:00", "   ", "page_view", "direct", "(none)", "Desktop", "US", HUMAN_UA, "0.00"],
            # Invalid event_type
            ["E4", "U1", "2026-10-10T10:03:00Z", "+00:00", "/products", "scroll_90", "direct", "(none)", "Desktop", "US", HUMAN_UA, "0.00"],
            # Invalid timestamp
            ["E5", "U1", "2026-99-99T00:00:00Z", "+00:00", "/products", "page_view", "direct", "(none)", "Desktop", "US", HUMAN_UA, "0.00"],
            # Negative and NaN revenue should sanitize safely to 0.00 without breaking pipeline
            ["E6", "U1", "2026-10-10T10:04:00Z", "+00:00", "/products", "page_view", "google", "organic", "Desktop", "US", HUMAN_UA, "-50.00"],
            ["E7", "U1", "2026-10-10T10:05:00Z", "+00:00", "/pricing", "page_view", "google", "organic", "Desktop", "US", HUMAN_UA, "NaN"],
        ]

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            raw_csv = _write_temp_raw_csv(tmp_dir, rows)
            summary = run_pipeline(raw_csv, tmp_dir / "out", tmp_dir / "dq.db")
            dq = summary["data_quality"]
            self.assertEqual(dq["raw_rows"], 9)
            self.assertEqual(dq["rejected_duplicate_event_id"], 1)
            self.assertEqual(dq["rejected_missing_id"], 2)
            self.assertEqual(dq["rejected_missing_page_path"], 1)
            self.assertEqual(dq["rejected_invalid_event_type"], 1)
            self.assertEqual(dq["rejected_invalid_timestamp"], 1)
            self.assertEqual(dq["sanitized_invalid_revenue"], 2)
            self.assertEqual(dq["clean_human_events"], 3)
            self.assertEqual(summary["kpis"]["total_revenue_usd"], 0.0)

    def test_30min_exact_and_subsecond_session_boundaries(self) -> None:
        rows = [
            # U1: 10:00:00.000Z -> 10:30:00.000Z (EXACTLY 1800.000000s -> SAME session)
            ["E1", "U1", "2026-10-10T10:00:00Z", "+00:00", "/", "page_view", "direct", "(none)", "Desktop", "US", HUMAN_UA, "0.00"],
            ["E2", "U1", "2026-10-10T10:30:00Z", "+00:00", "/products", "page_view", "direct", "(none)", "Desktop", "US", HUMAN_UA, "0.00"],
            # U1: 11:00:00.000001Z (1800.000001s after E2 -> NEW session, single-page bounce)
            ["E3", "U1", "2026-10-10T11:00:00.000001Z", "+00:00", "/blog", "page_view", "linkedin", "social", "Desktop", "US", HUMAN_UA, "0.00"],
            # U2: 14:23:17.500Z -> 14:53:17.500Z (EXACTLY 1800.000000s -> SAME session)
            ["E4", "U2", "2026-10-10T14:23:17.500Z", "+00:00", "/", "page_view", "google", "organic", "Mobile", "IN", HUMAN_UA, "0.00"],
            ["E5", "U2", "2026-10-10T14:53:17.500Z", "+00:00", "/pricing", "page_view", "google", "organic", "Mobile", "IN", HUMAN_UA, "0.00"],
            # U3: 16:00:00.800Z -> 16:30:00.900Z (1800.100000s -> NEW session, 2 single-page bounces)
            ["E6", "U3", "2026-10-10T16:00:00.800Z", "+00:00", "/", "page_view", "direct", "(none)", "Desktop", "GB", HUMAN_UA, "0.00"],
            ["E7", "U3", "2026-10-10T16:30:00.900Z", "+00:00", "/about", "page_view", "direct", "(none)", "Desktop", "GB", HUMAN_UA, "0.00"],
        ]

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            db_path = tmp_dir / "boundary.db"
            raw_csv = _write_temp_raw_csv(tmp_dir, rows)
            summary = run_pipeline(raw_csv, tmp_dir / "out", db_path)
            sql_res = run_sql_analytics(db_path)

            # Expected: U1=2 sessions (1 bounce), U2=1 session (0 bounce), U3=2 sessions (2 bounces) => 5 sessions, 3 bounces
            self.assertEqual(summary["kpis"]["total_sessions"], 5)
            self.assertEqual(summary["kpis"]["bounce_sessions"], 3)
            self.assertEqual(summary["kpis"]["bounce_rate_pct"], 60.0)
            self.assertEqual(sql_res["session_parity"]["sql_recomputed_sessions"], 5)
            self.assertEqual(sql_res["session_parity"]["python_fact_sessions"], 5)

    def test_sequential_funnel_out_of_order_events_parity(self) -> None:
        rows = [
            # Session U_OO1: Hits /cart FIRST (seq 1), then /products (seq 2), then add_to_cart (seq 3),
            # then /checkout (seq 4), then purchase (seq 5) -> MUST reach all 5 stages!
            ["O1", "U_OO1", "2026-10-10T10:00:00Z", "+00:00", "/cart", "page_view", "direct", "(none)", "Desktop", "US", HUMAN_UA, "0.00"],
            ["O2", "U_OO1", "2026-10-10T10:01:00Z", "+00:00", "/products", "page_view", "direct", "(none)", "Desktop", "US", HUMAN_UA, "0.00"],
            ["O3", "U_OO1", "2026-10-10T10:02:00Z", "+00:00", "/product-detail", "add_to_cart", "direct", "(none)", "Desktop", "US", HUMAN_UA, "0.00"],
            ["O4", "U_OO1", "2026-10-10T10:03:00Z", "+00:00", "/checkout", "begin_checkout", "direct", "(none)", "Desktop", "US", HUMAN_UA, "0.00"],
            ["O5", "U_OO1", "2026-10-10T10:04:00Z", "+00:00", "/order-confirmation", "purchase", "direct", "(none)", "Desktop", "US", HUMAN_UA, "99.00"],
            # Session U_OO2: Hits /checkout FIRST (seq 1), then /products (seq 2), then /cart (seq 3),
            # with NO checkout after cart -> MUST stop at Step 3 (Added to Cart)!
            ["P1", "U_OO2", "2026-10-10T11:00:00Z", "+00:00", "/checkout", "page_view", "google", "cpc", "Mobile", "IN", HUMAN_UA, "0.00"],
            ["P2", "U_OO2", "2026-10-10T11:01:00Z", "+00:00", "/products", "page_view", "google", "cpc", "Mobile", "IN", HUMAN_UA, "0.00"],
            ["P3", "U_OO2", "2026-10-10T11:02:00Z", "+00:00", "/cart", "page_view", "google", "cpc", "Mobile", "IN", HUMAN_UA, "0.00"],
        ]

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            db_path = tmp_dir / "funnel.db"
            raw_csv = _write_temp_raw_csv(tmp_dir, rows)
            summary = run_pipeline(raw_csv, tmp_dir / "out", db_path)
            sql_res = run_sql_analytics(db_path)

            py_funnel = [
                summary["kpis"]["funnel_counts"]["step_1_visit"],
                summary["kpis"]["funnel_counts"]["step_2_product"],
                summary["kpis"]["funnel_counts"]["step_3_cart"],
                summary["kpis"]["funnel_counts"]["step_4_checkout"],
                summary["kpis"]["funnel_counts"]["step_5_purchase"],
            ]
            sql_funnel = [row["sessions"] for row in sql_res["funnel"]]
            self.assertEqual(py_funnel, [2, 2, 2, 1, 1])
            self.assertEqual(sql_funnel, py_funnel)

    def test_manual_verification_sample_reconciliation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            db_path = tmp_dir / "manual.db"
            summary = run_pipeline(MANUAL_SAMPLE_FILE, tmp_dir / "out", db_path)
            sql_res = run_sql_analytics(db_path)

            self.assertEqual(summary["data_quality"]["raw_rows"], 14)
            self.assertEqual(summary["data_quality"]["total_rejected"], 4)
            self.assertEqual(summary["data_quality"]["clean_human_events"], 10)
            self.assertEqual(summary["kpis"]["total_sessions"], 4)
            self.assertEqual(summary["kpis"]["bounce_sessions"], 2)
            self.assertEqual(summary["kpis"]["bounce_rate_pct"], 50.0)
            self.assertEqual(summary["kpis"]["funnel_counts"]["step_5_purchase"], 1)
            self.assertEqual(summary["kpis"]["total_revenue_usd"], 120.0)

            self.assertEqual(sql_res["session_parity"]["sql_recomputed_sessions"], 4)
            self.assertEqual(sql_res["kpis"]["total_sessions"], 4)
            self.assertEqual(sql_res["kpis"]["bounce_sessions"], 2)
            self.assertEqual(sql_res["funnel"][4]["sessions"], 1)

    def test_full_dataset_python_and_sql_acceptance_criteria(self) -> None:
        self.assertTrue(RAW_EVENTS_FILE.exists(), "Raw dataset must exist")
        self.assertTrue(SQLITE_DB_FILE.exists(), "SQLite database must exist")

        summary = run_pipeline(RAW_EVENTS_FILE, PROCESSED_DATA_DIR, SQLITE_DB_FILE)
        sql_res = run_sql_analytics(SQLITE_DB_FILE)

        py_kpis = summary["kpis"]
        sql_kpis = sql_res["kpis"]

        self.assertEqual(py_kpis["total_sessions"], sql_kpis["total_sessions"])
        self.assertEqual(py_kpis["unique_users"], sql_kpis["unique_users"])
        self.assertEqual(py_kpis["total_page_views"], sql_kpis["total_page_views"])
        self.assertEqual(py_kpis["bounce_sessions"], sql_kpis["bounce_sessions"])
        self.assertEqual(py_kpis["bounce_rate_pct"], sql_kpis["bounce_rate_pct"])
        self.assertEqual(py_kpis["conversion_rate_pct"], sql_kpis["conversion_rate_pct"])
        self.assertEqual(py_kpis["total_revenue_usd"], sql_kpis["total_revenue_usd"])

        self.assertEqual(
            sql_res["session_parity"]["sql_recomputed_sessions"],
            sql_res["session_parity"]["python_fact_sessions"],
        )

        py_funnel = [
            py_kpis["funnel_counts"]["step_1_visit"],
            py_kpis["funnel_counts"]["step_2_product"],
            py_kpis["funnel_counts"]["step_3_cart"],
            py_kpis["funnel_counts"]["step_4_checkout"],
            py_kpis["funnel_counts"]["step_5_purchase"],
        ]
        sql_funnel = [row["sessions"] for row in sql_res["funnel"]]
        self.assertEqual(py_funnel, sql_funnel)
        for i in range(len(sql_funnel) - 1):
            self.assertGreaterEqual(sql_funnel[i], sql_funnel[i + 1])

        self.assertGreaterEqual(len(sql_res["top_pages"]), 5)
        self.assertGreaterEqual(len(sql_res["traffic_sources"]), 5)


if __name__ == "__main__":
    unittest.main()
