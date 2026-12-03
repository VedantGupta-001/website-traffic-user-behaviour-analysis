"""Reproducible sample dataset generator for Project 28.

Generates:
1. data/raw/web_events_raw.csv - realistic multi-week web traffic log with embedded
   key test cases: bot traffic (UA + burst), single-page sessions, mixed timezones,
   duplicate event IDs, null fields, malformed timestamps, and unnormalized URLs.
2. data/raw/manual_verify_sample.csv - small deterministic dataset (18 events) for
   hand-verified sessionisation, bounce, timezone, and funnel checks.
"""

from __future__ import annotations

import csv
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

from src.config import (
    COUNTRIES,
    MANUAL_SAMPLE_FILE,
    RAW_DATA_DIR,
    RAW_EVENTS_FILE,
    TIMEZONE_BY_COUNTRY,
    TRAFFIC_SOURCES,
)

RAW_COLUMNS = [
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

HUMAN_USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_5) AppleWebKit/605.1.15 Safari/605.1.15",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148",
    "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 Chrome/126.0.0.0 Mobile Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64; rv:127.0) Gecko/20100101 Firefox/127.0",
]

BOT_USER_AGENTS = [
    "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)",
    "Mozilla/5.0 (compatible; bingbot/2.0; +http://www.bing.com/bingbot.htm)",
    "python-requests/2.31.0",
    "curl/8.4.0",
    "Mozilla/5.0 (X11; Linux x86_64) HeadlessChrome/125.0.0.0 Safari/537.36",
    "Scrapy/2.11.1 (+https://scrapy.org)",
]


def _format_ts_with_offset(dt_utc: datetime, offset_str: str, style: int) -> str:
    """Format a UTC datetime into the user's local offset string for timezone testing."""
    sign = 1 if offset_str[0] == "+" else -1
    hh, mm = map(int, offset_str[1:].split(":"))
    tz = timezone(sign * timedelta(hours=hh, minutes=mm))
    local_dt = dt_utc.astimezone(tz)
    if style == 0:
        return local_dt.isoformat()
    if style == 1:
        # Express in Z (UTC) regardless of user's declared timezone
        return dt_utc.strftime("%Y-%m-%dT%H:%M:%SZ")
    # Space-separated ISO with offset
    return local_dt.strftime("%Y-%m-%d %H:%M:%S") + offset_str


def generate_main_dataset(output_path: Path = RAW_EVENTS_FILE, seed: int = 28) -> int:
    """Generate ~6,000+ raw web analytics events over 30 days (2026-10-01 to 2026-10-30)."""
    rng = random.Random(seed)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    start_utc = datetime(2026, 10, 1, 0, 0, 0, tzinfo=timezone.utc)
    rows: list[dict[str, str]] = []
    event_counter = 1

    def next_event_id() -> str:
        nonlocal event_counter
        eid = f"EVT{event_counter:06d}"
        event_counter += 1
        return eid

    # Create 750 human user profiles
    users = []
    for i in range(1, 751):
        country = rng.choices(COUNTRIES, weights=[36, 24, 12, 9, 8, 6, 5])[0]
        device = rng.choices(["Desktop", "Mobile", "Tablet"], weights=[52, 41, 7])[0]
        ua = HUMAN_USER_AGENTS[0] if device == "Desktop" else HUMAN_USER_AGENTS[2]
        if device == "Desktop" and rng.random() < 0.35:
            ua = HUMAN_USER_AGENTS[1]
        elif device == "Mobile" and rng.random() < 0.5:
            ua = HUMAN_USER_AGENTS[3]
        users.append(
            {
                "user_id": f"USR{i:04d}",
                "country": country,
                "tz": TIMEZONE_BY_COUNTRY[country],
                "device": device,
                "ua": ua,
            }
        )

    # Generate ~1,850 human sessions across 30 days
    for user in users:
        n_sessions = rng.choices([1, 2, 3, 4, 5], weights=[38, 30, 18, 9, 5])[0]
        # Start on a random day/hour and space subsequent sessions by > 45 minutes
        cursor_dt = start_utc + timedelta(
            days=rng.randint(0, 29),
            hours=rng.randint(0, 23),
            minutes=rng.randint(0, 59),
            seconds=rng.randint(0, 59),
        )

        for _ in range(n_sessions):
            if cursor_dt >= start_utc + timedelta(days=30):
                break

            src_name, med_name, _ = rng.choices(
                TRAFFIC_SOURCES, weights=[28, 6, 18, 20, 9, 8, 7, 4]
            )[0]
            ts_style = rng.choices([0, 1, 2], weights=[50, 30, 20])[0]

            # Decide session behaviour profile:
            # ~34% single-page bounce, ~28% browse only, ~18% product->cart abandon,
            # ~10% checkout abandon, ~10% full purchase (varies slightly by source)
            convert_boost = 0.04 if src_name in ("newsletter", "google") and med_name != "social" else 0.0
            bounce_penalty = 0.08 if med_name == "social" else 0.0

            roll = rng.random()
            if roll < 0.32 + bounce_penalty:
                # Single-page bounce session
                landing = rng.choices(
                    ["/", "/blog", "/products", "/pricing", "/about"],
                    weights=[40, 25, 18, 10, 7],
                )[0]
                # Deliberately include occasional trailing slash / uppercase URL noise
                noisy_path = landing.upper() + "/" if (landing != "/" and rng.random() < 0.06) else landing
                rows.append(
                    {
                        "event_id": next_event_id(),
                        "user_id": user["user_id"],
                        "event_timestamp": _format_ts_with_offset(cursor_dt, user["tz"], ts_style),
                        "user_timezone": user["tz"],
                        "page_path": noisy_path,
                        "event_type": "page_view",
                        "traffic_source": src_name,
                        "traffic_medium": med_name,
                        "device_type": user["device"],
                        "country": user["country"],
                        "user_agent": user["ua"],
                        "revenue_usd": "0.00",
                    }
                )
                session_end = cursor_dt
            else:
                # Multi-step session
                t = cursor_dt
                path_seq: list[tuple[str, str, float]] = []

                entry = rng.choices(["/", "/products", "/blog"], weights=[62, 26, 12])[0]
                path_seq.append((entry, "page_view", 0.0))

                if entry == "/blog":
                    t_step = rng.randint(25, 180)
                    path_seq.append(("/products", "page_view", 0.0))
                elif entry == "/":
                    path_seq.append(("/products", "page_view", 0.0))

                # Decide how far into the funnel this session advances
                funnel_roll = rng.random() - convert_boost
                if funnel_roll < 0.36:
                    # Browse additional content / pricing / detail and leave
                    extra = rng.choice(["/product-detail", "/pricing", "/about", "/contact"])
                    path_seq.append((extra, "page_view", 0.0))
                elif funnel_roll < 0.62:
                    # Product detail + add to cart, then abandon
                    path_seq.append(("/product-detail", "page_view", 0.0))
                    path_seq.append(("/product-detail", "add_to_cart", 0.0))
                    path_seq.append(("/cart", "page_view", 0.0))
                elif funnel_roll < 0.80:
                    # Reached checkout, abandoned
                    path_seq.append(("/product-detail", "page_view", 0.0))
                    path_seq.append(("/product-detail", "add_to_cart", 0.0))
                    path_seq.append(("/cart", "page_view", 0.0))
                    path_seq.append(("/checkout", "begin_checkout", 0.0))
                    path_seq.append(("/checkout", "page_view", 0.0))
                else:
                    # Full purchase conversion
                    order_val = round(rng.uniform(35.0, 320.0), 2)
                    path_seq.append(("/product-detail", "page_view", 0.0))
                    path_seq.append(("/product-detail", "add_to_cart", 0.0))
                    path_seq.append(("/cart", "page_view", 0.0))
                    path_seq.append(("/checkout", "begin_checkout", 0.0))
                    path_seq.append(("/checkout", "page_view", 0.0))
                    path_seq.append(("/order-confirmation", "purchase", order_val))
                    path_seq.append(("/order-confirmation", "page_view", 0.0))

                for idx, (pg, ev_type, rev) in enumerate(path_seq):
                    if idx > 0:
                        t += timedelta(seconds=rng.randint(15, 240))
                    noisy_pg = pg.upper() if (pg != "/" and rng.random() < 0.04) else pg
                    rows.append(
                        {
                            "event_id": next_event_id(),
                            "user_id": user["user_id"],
                            "event_timestamp": _format_ts_with_offset(t, user["tz"], ts_style),
                            "user_timezone": user["tz"],
                            "page_path": noisy_pg,
                            "event_type": ev_type,
                            "traffic_source": src_name,
                            "traffic_medium": med_name,
                            "device_type": user["device"],
                            "country": user["country"],
                            "user_agent": user["ua"],
                            "revenue_usd": f"{rev:.2f}",
                        }
                    )
                session_end = t

            # Advance cursor beyond 30-min timeout for the user's next session
            cursor_dt = session_end + timedelta(minutes=rng.randint(45, 3200))

    # Inject Key Test Case 1a: Known User-Agent Bots (~220 events)
    for b_idx in range(1, 23):
        bot_uid = f"BOT_UA_{b_idx:03d}"
        bot_ua = rng.choice(BOT_USER_AGENTS)
        t = start_utc + timedelta(days=rng.randint(0, 29), hours=rng.randint(0, 23))
        for _ in range(rng.randint(6, 14)):
            t += timedelta(seconds=rng.randint(2, 20))
            rows.append(
                {
                    "event_id": next_event_id(),
                    "user_id": bot_uid,
                    "event_timestamp": t.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "user_timezone": "+00:00",
                    "page_path": rng.choice(["/", "/products", "/pricing", "/blog", "/about"]),
                    "event_type": "page_view",
                    "traffic_source": "direct",
                    "traffic_medium": "(none)",
                    "device_type": "Desktop",
                    "country": "US",
                    "user_agent": bot_ua,
                    "revenue_usd": "0.00",
                }
            )

    # Inject Key Test Case 1b: Behavioral Burst Bots (normal-looking UA, 16 hits in 5 seconds)
    for b_idx in range(1, 6):
        burst_uid = f"BOT_BURST_{b_idx:02d}"
        t = start_utc + timedelta(days=rng.randint(1, 25), hours=rng.randint(0, 22))
        for step in range(16):
            rows.append(
                {
                    "event_id": next_event_id(),
                    "user_id": burst_uid,
                    "event_timestamp": (t + timedelta(milliseconds=step * 300)).isoformat(),
                    "user_timezone": "+00:00",
                    "page_path": rng.choice(["/", "/products", "/product-detail", "/pricing"]),
                    "event_type": "page_view",
                    "traffic_source": "direct",
                    "traffic_medium": "(none)",
                    "device_type": "Desktop",
                    "country": "DE",
                    "user_agent": HUMAN_USER_AGENTS[0],
                    "revenue_usd": "0.00",
                }
            )

    # Inject Data Quality Issues:
    # 1. Exact duplicate event_ids (25 rows)
    human_sample = rng.sample(rows[:500], 25)
    for dup in human_sample:
        rows.append(dict(dup))

    # 2. Missing user_id (10 rows)
    for _ in range(10):
        rows.append(
            {
                "event_id": next_event_id(),
                "user_id": "",
                "event_timestamp": "2026-10-15T12:00:00Z",
                "user_timezone": "+00:00",
                "page_path": "/",
                "event_type": "page_view",
                "traffic_source": "direct",
                "traffic_medium": "(none)",
                "device_type": "Desktop",
                "country": "US",
                "user_agent": HUMAN_USER_AGENTS[0],
                "revenue_usd": "0.00",
            }
        )

    # 3. Malformed timestamps (8 rows)
    for bad_ts in ["not-a-timestamp", "2026-13-45T99:00:00Z", "", "N/A", "2026/99/01", "invalid", "null", "0000-00-00"]:
        rows.append(
            {
                "event_id": next_event_id(),
                "user_id": "USR0001",
                "event_timestamp": bad_ts,
                "user_timezone": "+00:00",
                "page_path": "/",
                "event_type": "page_view",
                "traffic_source": "direct",
                "traffic_medium": "(none)",
                "device_type": "Desktop",
                "country": "US",
                "user_agent": HUMAN_USER_AGENTS[0],
                "revenue_usd": "0.00",
            }
        )

    # 4. Missing page_path (6 rows)
    for _ in range(6):
        rows.append(
            {
                "event_id": next_event_id(),
                "user_id": "USR0002",
                "event_timestamp": "2026-10-16T14:22:00Z",
                "user_timezone": "+00:00",
                "page_path": "",
                "event_type": "page_view",
                "traffic_source": "google",
                "traffic_medium": "organic",
                "device_type": "Mobile",
                "country": "IN",
                "user_agent": HUMAN_USER_AGENTS[2],
                "revenue_usd": "0.00",
            }
        )

    # Shuffle rows so sessionisation must sort by timestamp properly
    rng.shuffle(rows)

    with output_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=RAW_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)

    return len(rows)


def generate_manual_verify_dataset(output_path: Path = MANUAL_SAMPLE_FILE) -> int:
    """Create a small, hand-traceable 20-row dataset covering every Key Test Case."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    ua_human = HUMAN_USER_AGENTS[0]
    ua_bot = "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"

    # Expected clean outcomes after cleaning & 30-min sessionisation:
    # - M_U1: 2 sessions (split by 35-min gap); S1=2 pages (not bounce), S2=1 page (bounce)
    # - M_U2: 1 session despite mixed timezone strings (+05:30 & Z only 5 mins apart!) -> full 5-step purchase ($120.00)
    # - M_U3: 1 single-page bounce session on /blog
    # - M_BOT1: filtered out (Googlebot UA)
    # - M_DUP: duplicate EVT_M01 filtered out
    # - M_BAD_TS: invalid timestamp filtered out
    # Total clean human sessions = 4; bounces = 2 (50.0%); purchases = 1 (25.0% conversion)
    sample_rows = [
        # M_U1 Session 1: 10:00 UTC and 10:10 UTC (10 min apart -> same session)
        ("EVT_M01", "M_U1", "2026-10-10T10:00:00Z", "+00:00", "/", "page_view", "google", "organic", "Desktop", "GB", ua_human, "0.00"),
        ("EVT_M02", "M_U1", "2026-10-10T10:10:00+00:00", "+00:00", "/products/", "page_view", "google", "organic", "Desktop", "GB", ua_human, "0.00"),
        # Duplicate of EVT_M01 (should be deduplicated)
        ("EVT_M01", "M_U1", "2026-10-10T10:00:00Z", "+00:00", "/", "page_view", "google", "organic", "Desktop", "GB", ua_human, "0.00"),
        # M_U1 Session 2: 10:45 UTC (35 min after 10:10 -> NEW session, single-page bounce)
        ("EVT_M03", "M_U1", "2026-10-10T10:45:00Z", "+00:00", "/pricing", "page_view", "direct", "(none)", "Desktop", "GB", ua_human, "0.00"),
        # M_U2: Timezone test across midnight UTC!
        # 2026-10-11 05:25:00+05:30 == 2026-10-10 23:55:00 UTC
        # 2026-10-10 23:59:00Z     == 2026-10-10 23:59:00 UTC (4 min later)
        # 2026-10-11 05:32:00+05:30 == 2026-10-11 00:02:00 UTC (3 min later, crosses UTC midnight!)
        ("EVT_M04", "M_U2", "2026-10-11T05:25:00+05:30", "+05:30", "/", "page_view", "newsletter", "email", "Mobile", "IN", ua_human, "0.00"),
        ("EVT_M05", "M_U2", "2026-10-10T23:59:00Z", "+05:30", "/products", "page_view", "newsletter", "email", "Mobile", "IN", ua_human, "0.00"),
        ("EVT_M06", "M_U2", "2026-10-11T05:32:00+05:30", "+05:30", "/product-detail", "add_to_cart", "newsletter", "email", "Mobile", "IN", ua_human, "0.00"),
        ("EVT_M07", "M_U2", "2026-10-11T05:34:00+05:30", "+05:30", "/cart", "page_view", "newsletter", "email", "Mobile", "IN", ua_human, "0.00"),
        ("EVT_M08", "M_U2", "2026-10-11T05:36:00+05:30", "+05:30", "/checkout", "begin_checkout", "newsletter", "email", "Mobile", "IN", ua_human, "0.00"),
        ("EVT_M09", "M_U2", "2026-10-11T05:38:00+05:30", "+05:30", "/order-confirmation", "purchase", "newsletter", "email", "Mobile", "IN", ua_human, "120.00"),
        # M_U3: Single-page bounce session in EST (-05:00)
        ("EVT_M10", "M_U3", "2026-10-10T18:00:00-05:00", "-05:00", "/blog", "page_view", "linkedin", "social", "Desktop", "US", ua_human, "0.00"),
        # Bot user (2 hits -> both rejected)
        ("EVT_M11", "M_BOT1", "2026-10-10T12:00:00Z", "+00:00", "/", "page_view", "direct", "(none)", "Desktop", "US", ua_bot, "0.00"),
        ("EVT_M12", "M_BOT1", "2026-10-10T12:00:05Z", "+00:00", "/products", "page_view", "direct", "(none)", "Desktop", "US", ua_bot, "0.00"),
        # Invalid timestamp (rejected)
        ("EVT_M13", "M_U3", "bad-timestamp", "-05:00", "/about", "page_view", "direct", "(none)", "Desktop", "US", ua_human, "0.00"),
    ]

    with output_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(RAW_COLUMNS)
        writer.writerows(sample_rows)

    return len(sample_rows)


if __name__ == "__main__":
    RAW_DATA_DIR.mkdir(parents=True, exist_ok=True)
    main_n = generate_main_dataset()
    manual_n = generate_manual_verify_dataset()
    print(f"Generated {main_n} raw events -> {RAW_EVENTS_FILE}")
    print(f"Generated {manual_n} manual verification events -> {MANUAL_SAMPLE_FILE}")
