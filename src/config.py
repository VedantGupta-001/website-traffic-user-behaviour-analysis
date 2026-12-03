"""Configuration and domain rules for Project 28: Website Traffic & User Behaviour Analysis."""

from __future__ import annotations

import re
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
RAW_DATA_DIR = DATA_DIR / "raw"
PROCESSED_DATA_DIR = DATA_DIR / "processed"
DOCS_DIR = BASE_DIR / "docs"
SQL_DIR = BASE_DIR / "sql"
POWERBI_DIR = BASE_DIR / "powerbi"
NOTEBOOKS_DIR = BASE_DIR / "notebooks"

RAW_EVENTS_FILE = RAW_DATA_DIR / "web_events_raw.csv"
MANUAL_SAMPLE_FILE = RAW_DATA_DIR / "manual_verify_sample.csv"
SQLITE_DB_FILE = DATA_DIR / "analytics.db"

# Standard web analytics inactivity timeout: 30 minutes (1800 seconds)
SESSION_TIMEOUT_SECONDS = 30 * 60

# Behavioral bot detection threshold: >= 12 events within a 10-second sliding window
BOT_BURST_MAX_EVENTS = 12
BOT_BURST_WINDOW_SECONDS = 10

# Known crawler, headless browser, and automated HTTP client patterns
BOT_USER_AGENT_PATTERN = re.compile(
    r"(googlebot|bingbot|yandexbot|baiduspider|duckduckbot|slurp|"
    r"ahrefsbot|semrushbot|mj12bot|dotbot|petalbot|"
    r"python-requests|python-urllib|curl/|wget/|scrapy|httpclient|"
    r"headlesschrome|phantomjs|selenium|playwright|puppeteer|bot/|spider|crawler)",
    re.IGNORECASE,
)

VALID_EVENT_TYPES = {"page_view", "add_to_cart", "begin_checkout", "purchase"}

# Canonical page catalog: path -> (category, funnel_stage_order)
PAGE_CATALOG: dict[str, tuple[str, int]] = {
    "/": ("Landing", 1),
    "/products": ("Catalog", 2),
    "/product-detail": ("Product", 2),
    "/pricing": ("Product", 2),
    "/cart": ("Conversion", 3),
    "/checkout": ("Conversion", 4),
    "/order-confirmation": ("Conversion", 5),
    "/blog": ("Content", 0),
    "/about": ("Company", 0),
    "/contact": ("Company", 0),
}

# Traffic source -> (source_name, medium_name, channel_group)
TRAFFIC_SOURCES: list[tuple[str, str, str]] = [
    ("google", "organic", "Organic Search"),
    ("bing", "organic", "Organic Search"),
    ("google", "cpc", "Paid Search"),
    ("direct", "(none)", "Direct"),
    ("linkedin", "social", "Social"),
    ("facebook", "social", "Social"),
    ("newsletter", "email", "Email"),
    ("partner_blog", "referral", "Referral"),
]

DEVICE_TYPES = ["Desktop", "Mobile", "Tablet"]
COUNTRIES = ["US", "IN", "GB", "DE", "CA", "AU", "SG"]
TIMEZONE_BY_COUNTRY = {
    "US": "-05:00",
    "IN": "+05:30",
    "GB": "+00:00",
    "DE": "+01:00",
    "CA": "-05:00",
    "AU": "+10:00",
    "SG": "+08:00",
}
