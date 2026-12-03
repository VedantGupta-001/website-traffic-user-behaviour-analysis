"""Cleaning, timezone normalization, bot filtering, and 30-minute sessionisation pipeline.

Produces star-schema CSV tables ready for Oracle SQL / Power BI and loads a local
SQLite database (data/analytics.db) for reproducible SQL verification.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sqlite3
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from src.config import (
    BOT_BURST_MAX_EVENTS,
    BOT_BURST_WINDOW_SECONDS,
    BOT_USER_AGENT_PATTERN,
    PAGE_CATALOG,
    PROCESSED_DATA_DIR,
    RAW_EVENTS_FILE,
    SESSION_TIMEOUT_SECONDS,
    SQLITE_DB_FILE,
    TRAFFIC_SOURCES,
    VALID_EVENT_TYPES,
)


@dataclass
class CleanEvent:
    event_id: str
    user_id: str
    event_ts_utc: datetime
    raw_timestamp: str
    raw_timezone: str
    page_path: str
    event_type: str
    traffic_source: str
    traffic_medium: str
    channel_group: str
    device_type: str
    country: str
    user_agent: str
    revenue_usd: float


def normalize_page_path(raw_path: str) -> str:
    """Normalize URL path: strip query string/whitespace, lowercase, remove trailing slash."""
    path = (raw_path or "").strip().split("?", 1)[0].split("#", 1)[0].lower()
    if not path:
        return ""
    if not path.startswith("/"):
        path = "/" + path
    if len(path) > 1:
        path = path.rstrip("/")
    return path


def parse_offset_tz(tz_str: str) -> timezone | None:
    """Parse '+HH:MM', '-HH:MM', or 'Z' into a fixed-offset timezone."""
    s = (tz_str or "").strip().upper()
    if not s:
        return None
    if s in ("Z", "UTC", "+00:00", "-00:00"):
        return timezone.utc
    if len(s) in (5, 6) and s[0] in ("+", "-"):
        sign = 1 if s[0] == "+" else -1
        body = s[1:]
        if ":" in body:
            hh_s, mm_s = body.split(":", 1)
        elif len(body) == 4:
            hh_s, mm_s = body[:2], body[2:]
        else:
            return None
        if hh_s.isdigit() and mm_s.isdigit():
            hh, mm = int(hh_s), int(mm_s)
            if 0 <= hh <= 14 and 0 <= mm < 60:
                return timezone(sign * timedelta(hours=hh, minutes=mm))
    return None


def format_utc_iso(dt: datetime) -> str:
    """Format a datetime in UTC with fixed 6-digit microsecond ISO-8601 precision."""
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def parse_to_utc(raw_ts: str, fallback_tz_str: str = "+00:00") -> tuple[datetime, bool] | None:
    """Parse raw timestamp string and normalize to UTC datetime.

    Returns (utc_datetime, converted_from_non_utc) or None if invalid.
    """
    ts_clean = (raw_ts or "").strip()
    if not ts_clean:
        return None
    normalized = ts_clean[:-1] + "+00:00" if ts_clean.endswith(("Z", "z")) else ts_clean
    try:
        dt = datetime.fromisoformat(normalized)
    except ValueError:
        return None

    if dt.tzinfo is None:
        fallback_tz = parse_offset_tz(fallback_tz_str)
        if fallback_tz is None:
            fallback_tz = timezone.utc
        dt = dt.replace(tzinfo=fallback_tz)

    offset = dt.utcoffset()
    converted_from_non_utc = offset is not None and offset != timedelta(0)
    return dt.astimezone(timezone.utc), converted_from_non_utc


def resolve_channel_group(source: str, medium: str) -> str:
    """Map source and medium to a standard marketing channel group."""
    src = (source or "").strip().lower()
    med = (medium or "").strip().lower()
    for s_name, m_name, channel in TRAFFIC_SOURCES:
        if src == s_name and med == m_name:
            return channel
    if med == "organic":
        return "Organic Search"
    if med in ("cpc", "ppc", "paid"):
        return "Paid Search"
    if med == "social":
        return "Social"
    if med == "email":
        return "Email"
    if med == "referral":
        return "Referral"
    if src in ("direct", "(direct)", "") and med in ("(none)", "none", ""):
        return "Direct"
    return "Other"


def detect_burst_bot_users(
    events: list[CleanEvent],
    max_events: int = BOT_BURST_MAX_EVENTS,
    window_seconds: int = BOT_BURST_WINDOW_SECONDS,
) -> set[str]:
    """Identify user_ids exhibiting automated burst traffic (>= max_events in window_seconds)."""
    by_user: dict[str, list[datetime]] = defaultdict(list)
    for ev in events:
        by_user[ev.user_id].append(ev.event_ts_utc)

    burst_users: set[str] = set()
    for uid, timestamps in by_user.items():
        if len(timestamps) < max_events:
            continue
        timestamps.sort()
        left = 0
        for right in range(len(timestamps)):
            while (timestamps[right] - timestamps[left]).total_seconds() > window_seconds:
                left += 1
            if (right - left + 1) >= max_events:
                burst_users.add(uid)
                break
    return burst_users


def _compute_sequential_funnel(session_events: list[CleanEvent]) -> tuple[int, int, int, int, int]:
    """Compute strict chronological conversion funnel flags (1/0) for a session.

    Stage 1: Visit (always 1 for valid session)
    Stage 2: Product Viewed (/products, /product-detail, or /pricing)
    Stage 3: Added to Cart (add_to_cart event or /cart view, at/after Stage 2)
    Stage 4: Checkout Initiated (begin_checkout event or /checkout view, at/after Stage 3)
    Stage 5: Purchase Completed (purchase event or /order-confirmation view, at/after Stage 4)
    """
    s1 = 1
    s2 = s3 = s4 = s5 = 0

    for ev in session_events:
        if s2 == 0 and ev.page_path in ("/products", "/product-detail", "/pricing"):
            s2 = 1
        if s2 == 1 and s3 == 0 and (ev.event_type == "add_to_cart" or ev.page_path == "/cart"):
            s3 = 1
        if s3 == 1 and s4 == 0 and (ev.event_type == "begin_checkout" or ev.page_path == "/checkout"):
            s4 = 1
        if s4 == 1 and s5 == 0 and (ev.event_type == "purchase" or ev.page_path == "/order-confirmation"):
            s5 = 1

    return s1, s2, s3, s4, s5


def run_pipeline(
    raw_csv_path: Path = RAW_EVENTS_FILE,
    output_dir: Path = PROCESSED_DATA_DIR,
    sqlite_db_path: Path | None = SQLITE_DB_FILE,
    timeout_seconds: int = SESSION_TIMEOUT_SECONDS,
) -> dict[str, Any]:
    """Execute full cleaning, bot removal, sessionisation, star-schema export, and SQLite load."""
    output_dir.mkdir(parents=True, exist_ok=True)

    seen_event_ids: set[str] = set()
    candidate_events: list[CleanEvent] = []
    rejected_rows: list[dict[str, str]] = []
    dq_counts: Counter[str] = Counter()

    with raw_csv_path.open("r", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            dq_counts["raw_rows"] += 1
            event_id = (row.get("event_id") or "").strip()
            user_id = (row.get("user_id") or "").strip()
            raw_ts = (row.get("event_timestamp") or "").strip()
            raw_tz = (row.get("user_timezone") or "+00:00").strip() or "+00:00"
            page_path = normalize_page_path(row.get("page_path") or "")
            event_type = (row.get("event_type") or "").strip().lower()
            ua = (row.get("user_agent") or "").strip()

            def reject(reason: str) -> None:
                dq_counts[f"rejected_{reason}"] += 1
                rejected_row = dict(row)
                rejected_row["reject_reason"] = reason
                rejected_rows.append(rejected_row)

            if not event_id or not user_id:
                reject("missing_id")
                continue
            if event_id in seen_event_ids:
                reject("duplicate_event_id")
                continue
            seen_event_ids.add(event_id)

            if not page_path:
                reject("missing_page_path")
                continue
            if event_type not in VALID_EVENT_TYPES:
                reject("invalid_event_type")
                continue

            parsed_ts = parse_to_utc(raw_ts, raw_tz)
            if parsed_ts is None:
                reject("invalid_timestamp")
                continue
            ts_utc, converted_from_non_utc = parsed_ts

            if BOT_USER_AGENT_PATTERN.search(ua):
                reject("bot_user_agent")
                continue

            raw_rev_str = (row.get("revenue_usd") or "").strip()
            rev = 0.0
            if raw_rev_str:
                try:
                    parsed_rev = float(raw_rev_str)
                    if not math.isfinite(parsed_rev) or parsed_rev < 0:
                        dq_counts["sanitized_invalid_revenue"] += 1
                        rev = 0.0
                    else:
                        rev = round(parsed_rev, 2)
                except ValueError:
                    dq_counts["sanitized_invalid_revenue"] += 1
                    rev = 0.0

            src = (row.get("traffic_source") or "direct").strip().lower() or "direct"
            med = (row.get("traffic_medium") or "(none)").strip().lower() or "(none)"
            channel = resolve_channel_group(src, med)
            device = (row.get("device_type") or "Unknown").strip().title() or "Unknown"
            country = (row.get("country") or "XX").strip().upper() or "XX"

            if converted_from_non_utc:
                dq_counts["events_converted_from_non_utc_tz"] += 1

            candidate_events.append(
                CleanEvent(
                    event_id=event_id,
                    user_id=user_id,
                    event_ts_utc=ts_utc,
                    raw_timestamp=raw_ts,
                    raw_timezone=raw_tz,
                    page_path=page_path,
                    event_type=event_type,
                    traffic_source=src,
                    traffic_medium=med,
                    channel_group=channel,
                    device_type=device,
                    country=country,
                    user_agent=ua,
                    revenue_usd=rev,
                )
            )

    # Layer 2 bot filtering: behavioral burst bots
    burst_bot_users = detect_burst_bot_users(candidate_events)
    clean_events: list[CleanEvent] = []
    for ev in candidate_events:
        if ev.user_id in burst_bot_users:
            dq_counts["rejected_bot_burst_traffic"] += 1
            rejected_rows.append(
                {
                    "event_id": ev.event_id,
                    "user_id": ev.user_id,
                    "event_timestamp": ev.raw_timestamp,
                    "user_timezone": ev.raw_timezone,
                    "page_path": ev.page_path,
                    "event_type": ev.event_type,
                    "traffic_source": ev.traffic_source,
                    "traffic_medium": ev.traffic_medium,
                    "device_type": ev.device_type,
                    "country": ev.country,
                    "user_agent": ev.user_agent,
                    "revenue_usd": f"{ev.revenue_usd:.2f}",
                    "reject_reason": "bot_burst_traffic",
                }
            )
        else:
            clean_events.append(ev)

    dq_counts["clean_human_events"] = len(clean_events)
    dq_counts["total_rejected"] = len(rejected_rows)

    # Group by user and sort chronologically for 30-min inactivity sessionisation
    events_by_user: dict[str, list[CleanEvent]] = defaultdict(list)
    for ev in clean_events:
        events_by_user[ev.user_id].append(ev)

    # Build Dimension lookups
    dim_users_rows: list[dict[str, Any]] = []
    user_key_map: dict[str, int] = {}

    dim_pages_rows: list[dict[str, Any]] = []
    page_key_map: dict[str, int] = {}

    dim_sources_rows: list[dict[str, Any]] = []
    source_key_map: dict[tuple[str, str], int] = {}

    dim_dates_rows: list[dict[str, Any]] = []
    date_key_seen: set[int] = set()

    def ensure_page(path: str) -> int:
        if path not in page_key_map:
            pk = len(page_key_map) + 1
            page_key_map[path] = pk
            cat, stage_order = PAGE_CATALOG.get(path, ("Other", 0))
            dim_pages_rows.append(
                {
                    "page_key": pk,
                    "page_path": path,
                    "page_category": cat,
                    "funnel_stage_order": stage_order,
                }
            )
        return page_key_map[path]

    def ensure_source(src: str, med: str, channel: str) -> int:
        key = (src, med)
        if key not in source_key_map:
            sk = len(source_key_map) + 1
            source_key_map[key] = sk
            dim_sources_rows.append(
                {
                    "source_key": sk,
                    "source_name": src,
                    "medium_name": med,
                    "channel_group": channel,
                }
            )
        return source_key_map[key]

    def ensure_date(dt_utc: datetime) -> int:
        dk = int(dt_utc.strftime("%Y%m%d"))
        if dk not in date_key_seen:
            date_key_seen.add(dk)
            dow = dt_utc.isoweekday()
            dim_dates_rows.append(
                {
                    "date_key": dk,
                    "full_date": dt_utc.strftime("%Y-%m-%d"),
                    "year_num": dt_utc.year,
                    "quarter_num": (dt_utc.month - 1) // 3 + 1,
                    "month_num": dt_utc.month,
                    "month_name": dt_utc.strftime("%B"),
                    "day_of_month": dt_utc.day,
                    "day_of_week": dow,
                    "day_name": dt_utc.strftime("%A"),
                    "is_weekend": 1 if dow >= 6 else 0,
                }
            )
        return dk

    fact_sessions_rows: list[dict[str, Any]] = []
    fact_events_rows: list[dict[str, Any]] = []

    for uid in sorted(events_by_user.keys()):
        u_events = sorted(events_by_user[uid], key=lambda e: (e.event_ts_utc, e.event_id))
        uk = len(user_key_map) + 1
        user_key_map[uid] = uk
        dim_users_rows.append(
            {
                "user_key": uk,
                "user_id": uid,
                "first_seen_utc": format_utc_iso(u_events[0].event_ts_utc),
                "primary_country": u_events[0].country,
                "primary_device": u_events[0].device_type,
                "user_timezone": u_events[0].raw_timezone,
            }
        )

        # Split user's events into sessions using exact timedelta > timeout_seconds
        timeout_delta = timedelta(seconds=timeout_seconds)
        sessions_for_user: list[list[CleanEvent]] = [[u_events[0]]]
        for ev in u_events[1:]:
            gap_delta = ev.event_ts_utc - sessions_for_user[-1][-1].event_ts_utc
            if gap_delta > timeout_delta:
                sessions_for_user.append([ev])
            else:
                sessions_for_user[-1].append(ev)

        for s_idx, sess_events in enumerate(sessions_for_user, start=1):
            session_id = f"{uid}_S{s_idx:03d}"
            first_ev = sess_events[0]
            last_ev = sess_events[-1]

            s_date_key = ensure_date(first_ev.event_ts_utc)
            s_source_key = ensure_source(
                first_ev.traffic_source, first_ev.traffic_medium, first_ev.channel_group
            )
            entry_pk = ensure_page(first_ev.page_path)
            exit_pk = ensure_page(last_ev.page_path)

            duration_sec = int((last_ev.event_ts_utc - first_ev.event_ts_utc).total_seconds())
            page_views = sum(1 for e in sess_events if e.event_type == "page_view")
            unique_pages = len({e.page_path for e in sess_events})
            is_bounce = 1 if (page_views == 1 and len(sess_events) == 1) else 0
            f1, f2, f3, f4, f5 = _compute_sequential_funnel(sess_events)
            total_rev = round(sum(e.revenue_usd for e in sess_events), 2)

            fact_sessions_rows.append(
                {
                    "session_id": session_id,
                    "user_key": uk,
                    "date_key": s_date_key,
                    "source_key": s_source_key,
                    "entry_page_key": entry_pk,
                    "exit_page_key": exit_pk,
                    "device_type": first_ev.device_type,
                    "country": first_ev.country,
                    "session_start_utc": format_utc_iso(first_ev.event_ts_utc),
                    "session_end_utc": format_utc_iso(last_ev.event_ts_utc),
                    "session_start_hour_utc": first_ev.event_ts_utc.hour,
                    "session_duration_sec": duration_sec,
                    "event_count": len(sess_events),
                    "page_view_count": page_views,
                    "unique_pages_viewed": unique_pages,
                    "is_bounce": is_bounce,
                    "funnel_step_1_visit": f1,
                    "funnel_step_2_product": f2,
                    "funnel_step_3_cart": f3,
                    "funnel_step_4_checkout": f4,
                    "funnel_step_5_purchase": f5,
                    "revenue_usd": f"{total_rev:.2f}",
                }
            )

            for seq, ev in enumerate(sess_events, start=1):
                ev_dk = ensure_date(ev.event_ts_utc)
                ev_pk = ensure_page(ev.page_path)
                ev_sk = ensure_source(ev.traffic_source, ev.traffic_medium, ev.channel_group)
                fact_events_rows.append(
                    {
                        "event_id": ev.event_id,
                        "session_id": session_id,
                        "user_key": uk,
                        "date_key": ev_dk,
                        "page_key": ev_pk,
                        "source_key": ev_sk,
                        "event_ts_utc": format_utc_iso(ev.event_ts_utc),
                        "raw_timestamp": ev.raw_timestamp,
                        "raw_timezone": ev.raw_timezone,
                        "event_type": ev.event_type,
                        "session_event_seq": seq,
                        "device_type": ev.device_type,
                        "country": ev.country,
                        "revenue_usd": f"{ev.revenue_usd:.2f}",
                    }
                )

    # Sort dimensions cleanly
    dim_dates_rows.sort(key=lambda r: r["date_key"])
    dim_pages_rows.sort(key=lambda r: r["page_key"])
    dim_sources_rows.sort(key=lambda r: r["source_key"])
    dim_users_rows.sort(key=lambda r: r["user_key"])
    fact_sessions_rows.sort(key=lambda r: (r["session_start_utc"], r["session_id"]))
    fact_events_rows.sort(key=lambda r: (r["event_ts_utc"], r["event_id"]))

    # Write CSV outputs
    _write_csv(
        output_dir / "dim_date.csv",
        dim_dates_rows,
        ["date_key", "full_date", "year_num", "quarter_num", "month_num", "month_name", "day_of_month", "day_of_week", "day_name", "is_weekend"],
    )
    _write_csv(
        output_dir / "dim_pages.csv",
        dim_pages_rows,
        ["page_key", "page_path", "page_category", "funnel_stage_order"],
    )
    _write_csv(
        output_dir / "dim_traffic_sources.csv",
        dim_sources_rows,
        ["source_key", "source_name", "medium_name", "channel_group"],
    )
    _write_csv(
        output_dir / "dim_users.csv",
        dim_users_rows,
        ["user_key", "user_id", "first_seen_utc", "primary_country", "primary_device", "user_timezone"],
    )
    _write_csv(
        output_dir / "fact_sessions.csv",
        fact_sessions_rows,
        [
            "session_id", "user_key", "date_key", "source_key", "entry_page_key", "exit_page_key",
            "device_type", "country", "session_start_utc", "session_end_utc",
            "session_start_hour_utc", "session_duration_sec", "event_count", "page_view_count",
            "unique_pages_viewed", "is_bounce", "funnel_step_1_visit", "funnel_step_2_product",
            "funnel_step_3_cart", "funnel_step_4_checkout", "funnel_step_5_purchase", "revenue_usd",
        ],
    )
    _write_csv(
        output_dir / "fact_events.csv",
        fact_events_rows,
        [
            "event_id", "session_id", "user_key", "date_key", "page_key", "source_key",
            "event_ts_utc", "raw_timestamp", "raw_timezone", "event_type",
            "session_event_seq", "device_type", "country", "revenue_usd",
        ],
    )
    _write_csv(
        output_dir / "rejected_bot_and_invalid_events.csv",
        rejected_rows,
        [
            "event_id", "user_id", "event_timestamp", "user_timezone", "page_path",
            "event_type", "traffic_source", "traffic_medium", "device_type",
            "country", "user_agent", "revenue_usd", "reject_reason",
        ],
    )

    # Load SQLite DB if requested
    if sqlite_db_path is not None:
        _load_sqlite_db(
            sqlite_db_path,
            dim_dates_rows,
            dim_pages_rows,
            dim_sources_rows,
            dim_users_rows,
            fact_sessions_rows,
            fact_events_rows,
        )

    total_sessions = len(fact_sessions_rows)
    bounces = sum(r["is_bounce"] for r in fact_sessions_rows)
    s1 = sum(r["funnel_step_1_visit"] for r in fact_sessions_rows)
    s2 = sum(r["funnel_step_2_product"] for r in fact_sessions_rows)
    s3 = sum(r["funnel_step_3_cart"] for r in fact_sessions_rows)
    s4 = sum(r["funnel_step_4_checkout"] for r in fact_sessions_rows)
    s5 = sum(r["funnel_step_5_purchase"] for r in fact_sessions_rows)
    total_rev = round(sum(float(r["revenue_usd"]) for r in fact_sessions_rows), 2)
    avg_dur = round(
        sum(r["session_duration_sec"] for r in fact_sessions_rows) / total_sessions, 2
    ) if total_sessions else 0.0

    summary = {
        "data_quality": dict(dq_counts),
        "kpis": {
            "total_sessions": total_sessions,
            "unique_users": len(dim_users_rows),
            "clean_events": len(fact_events_rows),
            "total_page_views": sum(r["page_view_count"] for r in fact_sessions_rows),
            "bounce_sessions": bounces,
            "bounce_rate_pct": round((bounces / total_sessions) * 100, 2) if total_sessions else 0.0,
            "avg_session_duration_sec": avg_dur,
            "funnel_counts": {
                "step_1_visit": s1,
                "step_2_product": s2,
                "step_3_cart": s3,
                "step_4_checkout": s4,
                "step_5_purchase": s5,
            },
            "conversion_rate_pct": round((s5 / total_sessions) * 100, 2) if total_sessions else 0.0,
            "total_revenue_usd": total_rev,
        },
    }

    (output_dir / "pipeline_summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )
    return summary


def _write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def _load_sqlite_db(
    db_path: Path,
    dim_dates: list[dict[str, Any]],
    dim_pages: list[dict[str, Any]],
    dim_sources: list[dict[str, Any]],
    dim_users: list[dict[str, Any]],
    fact_sessions: list[dict[str, Any]],
    fact_events: list[dict[str, Any]],
) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()

    conn = sqlite3.connect(db_path)
    try:
        conn.executescript(
            """
            PRAGMA foreign_keys = ON;
            CREATE TABLE dim_date (
                date_key INTEGER PRIMARY KEY,
                full_date TEXT NOT NULL,
                year_num INTEGER NOT NULL,
                quarter_num INTEGER NOT NULL,
                month_num INTEGER NOT NULL,
                month_name TEXT NOT NULL,
                day_of_month INTEGER NOT NULL,
                day_of_week INTEGER NOT NULL,
                day_name TEXT NOT NULL,
                is_weekend INTEGER NOT NULL
            );
            CREATE TABLE dim_pages (
                page_key INTEGER PRIMARY KEY,
                page_path TEXT NOT NULL UNIQUE,
                page_category TEXT NOT NULL,
                funnel_stage_order INTEGER NOT NULL
            );
            CREATE TABLE dim_traffic_sources (
                source_key INTEGER PRIMARY KEY,
                source_name TEXT NOT NULL,
                medium_name TEXT NOT NULL,
                channel_group TEXT NOT NULL,
                UNIQUE(source_name, medium_name)
            );
            CREATE TABLE dim_users (
                user_key INTEGER PRIMARY KEY,
                user_id TEXT NOT NULL UNIQUE,
                first_seen_utc TEXT NOT NULL,
                primary_country TEXT NOT NULL,
                primary_device TEXT NOT NULL,
                user_timezone TEXT NOT NULL
            );
            CREATE TABLE fact_sessions (
                session_id TEXT PRIMARY KEY,
                user_key INTEGER NOT NULL REFERENCES dim_users(user_key),
                date_key INTEGER NOT NULL REFERENCES dim_date(date_key),
                source_key INTEGER NOT NULL REFERENCES dim_traffic_sources(source_key),
                entry_page_key INTEGER NOT NULL REFERENCES dim_pages(page_key),
                exit_page_key INTEGER NOT NULL REFERENCES dim_pages(page_key),
                device_type TEXT NOT NULL,
                country TEXT NOT NULL,
                session_start_utc TEXT NOT NULL,
                session_end_utc TEXT NOT NULL,
                session_start_hour_utc INTEGER NOT NULL,
                session_duration_sec INTEGER NOT NULL,
                event_count INTEGER NOT NULL,
                page_view_count INTEGER NOT NULL,
                unique_pages_viewed INTEGER NOT NULL,
                is_bounce INTEGER NOT NULL,
                funnel_step_1_visit INTEGER NOT NULL,
                funnel_step_2_product INTEGER NOT NULL,
                funnel_step_3_cart INTEGER NOT NULL,
                funnel_step_4_checkout INTEGER NOT NULL,
                funnel_step_5_purchase INTEGER NOT NULL,
                revenue_usd REAL NOT NULL
            );
            CREATE TABLE fact_events (
                event_id TEXT PRIMARY KEY,
                session_id TEXT NOT NULL REFERENCES fact_sessions(session_id),
                user_key INTEGER NOT NULL REFERENCES dim_users(user_key),
                date_key INTEGER NOT NULL REFERENCES dim_date(date_key),
                page_key INTEGER NOT NULL REFERENCES dim_pages(page_key),
                source_key INTEGER NOT NULL REFERENCES dim_traffic_sources(source_key),
                event_ts_utc TEXT NOT NULL,
                raw_timestamp TEXT NOT NULL,
                raw_timezone TEXT NOT NULL,
                event_type TEXT NOT NULL,
                session_event_seq INTEGER NOT NULL,
                device_type TEXT NOT NULL,
                country TEXT NOT NULL,
                revenue_usd REAL NOT NULL
            );
            """
        )

        def insert_many(table: str, rows: list[dict[str, Any]]) -> None:
            if not rows:
                return
            cols = list(rows[0].keys())
            placeholders = ", ".join("?" for _ in cols)
            sql = f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({placeholders})"
            conn.executemany(sql, [tuple(r[c] for c in cols) for r in rows])

        insert_many("dim_date", dim_dates)
        insert_many("dim_pages", dim_pages)
        insert_many("dim_traffic_sources", dim_sources)
        insert_many("dim_users", dim_users)
        insert_many("fact_sessions", fact_sessions)
        insert_many("fact_events", fact_events)
        conn.commit()
    finally:
        conn.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Clean and sessionise web analytics events.")
    parser.add_argument("--input", type=Path, default=RAW_EVENTS_FILE)
    parser.add_argument("--output-dir", type=Path, default=PROCESSED_DATA_DIR)
    parser.add_argument("--db", type=Path, default=SQLITE_DB_FILE)
    parser.add_argument("--timeout", type=int, default=SESSION_TIMEOUT_SECONDS)
    args = parser.parse_args()

    summary = run_pipeline(
        raw_csv_path=args.input,
        output_dir=args.output_dir,
        sqlite_db_path=args.db,
        timeout_seconds=args.timeout,
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
