"""Shared constants, formatting, validation, logo helpers, and UI styling for FinWise AI."""

from __future__ import annotations

import base64
import hashlib
import html
import math
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Project Constants
# ---------------------------------------------------------------------------
APP_NAME = "FinWise AI"
APP_TAGLINE = "Personal Finance Advisor"
EDUCATIONAL_DISCLAIMER = (
    "Financial insights are for educational purposes only. This application does not "
    "provide investment recommendations, guaranteed returns, or personalized tax advice."
)
DATA_SOURCE_NOTE = (
    "Figures shown reflect only the transactions you have entered or imported locally. "
    "Net balance represents recorded income minus recorded expenses and is not necessarily "
    "your actual bank account balance."
)

PROJECT_ROOT = Path(__file__).resolve().parent
DEFAULT_DB_PATH = PROJECT_ROOT / "finwise.db"
SAMPLE_CSV_PATH = PROJECT_ROOT / "sample_data" / "sample_transactions.csv"
LOGO_PATH = PROJECT_ROOT / "assets" / "mouri_tech_logo.png"
SIDEBAR_LOGO_PATH = PROJECT_ROOT / "assets" / "mouri_tech_sidebar_logo.png"

_LOGO_B64_CACHE: str | None = None


def get_logo_base64() -> str:
    """Return base64-encoded PNG bytes of the MOURI TECH logo (cached in memory)."""
    global _LOGO_B64_CACHE
    if _LOGO_B64_CACHE is None:
        if LOGO_PATH.exists():
            _LOGO_B64_CACHE = base64.b64encode(LOGO_PATH.read_bytes()).decode("ascii")
        else:
            _LOGO_B64_CACHE = ""
    return _LOGO_B64_CACHE


INCOME_SOURCES: tuple[str, ...] = (
    "Salary",
    "Freelancing",
    "Business",
    "Investments",
    "Other",
)

EXPENSE_CATEGORIES: tuple[str, ...] = (
    "Food",
    "Rent",
    "Shopping",
    "Transportation",
    "Utilities",
    "Entertainment",
    "Healthcare",
    "Education",
    "Subscriptions",
    "Other",
)

DISCRETIONARY_CATEGORIES: frozenset[str] = frozenset(
    {"Shopping", "Entertainment", "Subscriptions", "Food"}
)

REQUIRED_CSV_COLUMNS: tuple[str, ...] = (
    "date",
    "type",
    "category",
    "amount",
    "description",
)

TRANSACTION_TYPES: tuple[str, ...] = ("income", "expense")

# Lookup maps for case-insensitive canonicalization
_INCOME_MAP: dict[str, str] = {c.lower(): c for c in INCOME_SOURCES}
_EXPENSE_MAP: dict[str, str] = {c.lower(): c for c in EXPENSE_CATEGORIES}

# Theme palette (MOURI TECH brand palette: royal navy, ocean blue, cyan & metallic gray)
THEME_COLORS = {
    "navy": "#1F2C74",
    "navy_mid": "#1B3B82",
    "blue": "#2067A7",
    "blue_light": "#2291C7",
    "blue_soft": "#EAF5FC",
    "green": "#0D8A6A",
    "green_soft": "#E8F7F3",
    "red": "#C8333C",
    "red_soft": "#FCEEEF",
    "amber": "#C97A10",
    "amber_soft": "#FEF5E7",
    "slate_900": "#162040",
    "slate_700": "#3D4859",
    "slate_500": "#6B7280",
    "slate_200": "#DCE4F0",
    "slate_100": "#F0F4FA",
    "bg": "#F4F7FB",
    "card": "#FFFFFF",
}

CHART_PALETTE: list[str] = [
    "#1F2C74",
    "#2291C7",
    "#2067A7",
    "#0D8A6A",
    "#5A9BD5",
    "#808080",
    "#C8333C",
    "#3A5BA0",
    "#4CB5D8",
    "#64748B",
]


# ---------------------------------------------------------------------------
# Numeric & Currency Helpers
# ---------------------------------------------------------------------------
def to_decimal(value: Any, default: str = "0") -> Decimal:
    """Safely convert a numeric value to a 2-decimal-place Decimal."""
    if value is None or (isinstance(value, float) and value != value):
        return Decimal(default)
    if isinstance(value, Decimal):
        return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    text = str(value).strip().replace(",", "")
    if not text:
        return Decimal(default)
    text = re.sub(r"^(?:Rs\.?|INR|₹)\s*", "", text, flags=re.IGNORECASE)
    try:
        dec = Decimal(text)
    except (InvalidOperation, ValueError):
        raise ValueError(f"Invalid numeric amount: '{value}'")
    if not dec.is_finite():
        raise ValueError(f"Amount must be finite: '{value}'")
    return dec.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def round_money(value: Any) -> float:
    """Return a float rounded to exactly 2 decimal places using ROUND_HALF_UP."""
    return float(to_decimal(value))


def _format_indian_integer(num_str: str) -> str:
    """Format a non-negative integer string using Indian comma grouping (e.g. 12,34,567)."""
    if len(num_str) <= 3:
        return num_str
    last_three = num_str[-3:]
    rest = num_str[:-3]
    groups: list[str] = []
    while len(rest) > 2:
        groups.append(rest[-2:])
        rest = rest[:-2]
    if rest:
        groups.append(rest)
    groups.reverse()
    return ",".join(groups) + "," + last_three


def format_inr(amount: Any, show_sign: bool = False) -> str:
    """Format a value in INR notation, e.g. 'Rs. 25,000.00' or 'Rs. 1,25,000.00'."""
    try:
        dec = to_decimal(amount)
    except ValueError:
        return "Rs. 0.00"
    negative = dec < 0
    abs_dec = abs(dec)
    int_part, frac_part = f"{abs_dec:.2f}".split(".")
    grouped = _format_indian_integer(int_part)
    if negative:
        return f"-Rs. {grouped}.{frac_part}"
    if show_sign and dec > 0:
        return f"+Rs. {grouped}.{frac_part}"
    return f"Rs. {grouped}.{frac_part}"


def format_pct(value: float | None, decimals: int = 1, not_set_label: str = "Not set") -> str:
    """Format a percentage safely, returning a fallback label when None or NaN."""
    if value is None:
        return not_set_label
    try:
        num = float(value)
    except (TypeError, ValueError):
        return not_set_label
    if math.isnan(num) or math.isinf(num):
        return not_set_label
    return f"{num:.{decimals}f}%"


# ---------------------------------------------------------------------------
# Date & Month Helpers
# ---------------------------------------------------------------------------
DATE_INPUT_FORMATS: tuple[str, ...] = (
    "%Y-%m-%d",
    "%d-%m-%Y",
    "%d/%m/%Y",
    "%Y/%m/%d",
    "%d %b %Y",
    "%d %B %Y",
    "%Y-%m-%d %H:%M:%S",
)


def parse_date_string(raw: Any) -> str:
    """Validate and normalize a date input into ISO YYYY-MM-DD format."""
    if isinstance(raw, datetime):
        return raw.date().isoformat()
    if isinstance(raw, date):
        return raw.isoformat()
    if raw is None:
        raise ValueError("Date is required.")
    text = str(raw).strip()
    if not text:
        raise ValueError("Date is required.")
    for fmt in DATE_INPUT_FORMATS:
        try:
            return datetime.strptime(text, fmt).date().isoformat()
        except ValueError:
            continue
    raise ValueError(
        f"Invalid date '{text}'. Use YYYY-MM-DD (e.g., 2026-12-15) or DD-MM-YYYY."
    )


def month_key_from_date(iso_date: str) -> str:
    """Return YYYY-MM from an ISO date string."""
    return iso_date[:7]


def month_label(month_key: str) -> str:
    """Format YYYY-MM as 'December 2026'."""
    try:
        dt = datetime.strptime(month_key + "-01", "%Y-%m-%d")
        return dt.strftime("%B %Y")
    except ValueError:
        return month_key


def previous_month_key(month_key: str) -> str:
    """Return the preceding month key (YYYY-MM)."""
    year, month = int(month_key[:4]), int(month_key[5:7])
    if month == 1:
        return f"{year - 1:04d}-12"
    return f"{year:04d}-{month - 1:02d}"


def current_month_key() -> str:
    """Return the current local calendar month key (YYYY-MM)."""
    return date.today().strftime("%Y-%m")


# ---------------------------------------------------------------------------
# Validation & Fingerprinting
# ---------------------------------------------------------------------------
def validate_transaction_fields(
    tx_date: Any,
    tx_type: Any,
    category: Any,
    amount: Any,
    description: Any = "",
) -> dict[str, Any]:
    """Validate and normalize a single transaction record. Raises ValueError on invalid input."""
    iso_date = parse_date_string(tx_date)

    norm_type = str(tx_type or "").strip().lower()
    if norm_type not in TRANSACTION_TYPES:
        raise ValueError(
            f"Invalid type '{tx_type}'. Allowed values: income, expense."
        )

    raw_cat = str(category or "").strip()
    if not raw_cat:
        raise ValueError("Category is required.")
    if norm_type == "income":
        canon_cat = _INCOME_MAP.get(raw_cat.lower())
        if not canon_cat:
            allowed = ", ".join(INCOME_SOURCES)
            raise ValueError(
                f"Invalid income source '{raw_cat}'. Allowed: {allowed}."
            )
    else:
        canon_cat = _EXPENSE_MAP.get(raw_cat.lower())
        if not canon_cat:
            allowed = ", ".join(EXPENSE_CATEGORIES)
            raise ValueError(
                f"Invalid expense category '{raw_cat}'. Allowed: {allowed}."
            )

    dec_amount = to_decimal(amount)
    if dec_amount <= 0:
        raise ValueError("Amount must be greater than zero.")
    if dec_amount > Decimal("999999999.99"):
        raise ValueError("Amount exceeds maximum supported limit.")

    clean_desc = re.sub(r"\s+", " ", str(description or "")).strip()
    if len(clean_desc) > 250:
        raise ValueError("Description must be 250 characters or fewer.")

    normalized_amount = float(dec_amount)
    fingerprint = build_transaction_fingerprint(
        iso_date, norm_type, normalized_amount, canon_cat, clean_desc
    )

    return {
        "date": iso_date,
        "type": norm_type,
        "category": canon_cat,
        "amount": normalized_amount,
        "description": clean_desc,
        "fingerprint": fingerprint,
    }


def build_transaction_fingerprint(
    iso_date: str,
    tx_type: str,
    amount: float,
    category: str,
    description: str,
) -> str:
    """Create a deterministic SHA-256 hash to identify duplicate transactions."""
    amount_paise = int(to_decimal(amount) * 100)
    norm_desc = re.sub(r"\s+", " ", (description or "").strip()).lower()
    payload = f"{iso_date}|{tx_type.lower()}|{amount_paise}|{category.lower()}|{norm_desc}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def validate_month_key(month_key: str) -> str:
    """Validate YYYY-MM format."""
    text = str(month_key or "").strip()
    if not re.match(r"^\d{4}-(0[1-9]|1[0-2])$", text):
        raise ValueError(f"Invalid month '{month_key}'. Use YYYY-MM format.")
    return text


def validate_budget_fields(month_key: str, category: str, budget_limit: Any) -> dict[str, Any]:
    """Validate a monthly category budget entry."""
    valid_month = validate_month_key(month_key)
    canon_cat = _EXPENSE_MAP.get(str(category or "").strip().lower())
    if not canon_cat:
        raise ValueError(
            f"Invalid category '{category}'. Allowed: {', '.join(EXPENSE_CATEGORIES)}."
        )
    dec_limit = to_decimal(budget_limit)
    if dec_limit < 0:
        raise ValueError("Budget limit cannot be negative.")
    if dec_limit > Decimal("999999999.99"):
        raise ValueError("Budget limit exceeds maximum supported value.")
    return {
        "month": valid_month,
        "category": canon_cat,
        "budget_limit": float(dec_limit),
    }


def validate_savings_goal_fields(
    title: str,
    target_amount: Any,
    saved_amount: Any,
    target_date: Any,
    notes: str = "",
) -> dict[str, Any]:
    """Validate savings goal inputs."""
    clean_title = re.sub(r"\s+", " ", str(title or "")).strip()
    if not clean_title:
        raise ValueError("Goal name is required.")
    if len(clean_title) > 100:
        raise ValueError("Goal name must be 100 characters or fewer.")

    dec_target = to_decimal(target_amount)
    if dec_target <= 0:
        raise ValueError("Target amount must be greater than zero.")

    dec_saved = to_decimal(saved_amount)
    if dec_saved < 0:
        raise ValueError("Recorded savings cannot be negative.")

    iso_target_date = parse_date_string(target_date)
    clean_notes = re.sub(r"\s+", " ", str(notes or "")).strip()[:250]

    return {
        "title": clean_title,
        "target_amount": float(dec_target),
        "saved_amount": float(dec_saved),
        "target_date": iso_target_date,
        "notes": clean_notes,
    }


def escape_html(text: Any) -> str:
    """Safely escape user-supplied strings before placing in custom HTML cards."""
    return html.escape(str(text or ""), quote=True)


# ---------------------------------------------------------------------------
# Streamlit Custom CSS & Reusable UI Markup Helpers
# ---------------------------------------------------------------------------
CUSTOM_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');

:root {
    --mt-navy: #1F2C74;
    --mt-navy-deep: #131B4F;
    --mt-ocean: #2067A7;
    --mt-cyan: #2291C7;
    --mt-sky: #EAF5FC;
    --mt-gray: #808080;
    --mt-ink: #162040;
    --mt-bg: #F4F7FB;
    --mt-border: #DCE4F0;
    --mt-green: #0D8A6A;
    --mt-red: #C8333C;
    --mt-amber: #C97A10;
}

html, body, [class*="css"] {
    font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
    color: var(--mt-ink);
}

.stApp {
    background: radial-gradient(circle at top right, #EEF6FC 0%, #F4F7FB 45%, #F7F9FC 100%);
    color: var(--mt-ink);
}

.block-container {
    padding-top: 3.1rem;
    padding-bottom: 2.8rem;
    max-width: 1380px;
}

/* Position MOURI TECH logo prominently above Overview in top-left sidebar */
[data-testid="stSidebarHeader"] {
    padding: 1rem 1rem 0.65rem 1rem !important;
    height: auto !important;
    min-height: 0 !important;
    border-bottom: 1px solid rgba(255, 255, 255, 0.14);
    margin-bottom: 0.45rem;
}

[data-testid="stSidebarLogo"],
[data-testid="stLogo"] {
    height: 76px !important;
    width: auto !important;
    max-width: 100% !important;
    object-fit: contain !important;
    display: block !important;
}

[data-testid="stSidebarCollapseButton"] button {
    color: #DCE6F7 !important;
}

[data-testid="stSidebarNav"] {
    padding-top: 0.35rem !important;
}

h1, h2, h3, h4 {
    font-family: 'Plus Jakarta Sans', sans-serif !important;
    color: var(--mt-navy) !important;
    letter-spacing: -0.015em;
}

/* Sidebar: deep MOURI TECH royal-navy rail with cyan active accent */
[data-testid="stSidebar"] {
    background: linear-gradient(180deg, #121A4A 0%, #192563 52%, #142256 100%);
    border-right: 1px solid rgba(34, 145, 199, 0.28);
    box-shadow: 4px 0 24px rgba(18, 26, 74, 0.12);
}

[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p,
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] span,
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] li,
[data-testid="stSidebar"] label,
[data-testid="stSidebar"] small {
    color: #DCE6F7 !important;
}

[data-testid="stSidebarNav"] a {
    border-radius: 12px;
    margin: 3px 8px;
    padding: 0.5rem 0.85rem !important;
    transition: all 0.18s ease;
    border: 1px solid transparent;
}

[data-testid="stSidebarNav"] a span {
    color: #DDE7F8 !important;
    font-weight: 500;
    font-size: 0.9rem;
}

[data-testid="stSidebarNav"] a:hover {
    background-color: rgba(34, 145, 199, 0.20) !important;
    border-color: rgba(34, 145, 199, 0.30);
}

[data-testid="stSidebarNav"] a[aria-current="page"] {
    background: linear-gradient(95deg, #2067A7 0%, #2291C7 100%) !important;
    box-shadow: 0 4px 14px rgba(34, 145, 199, 0.35);
    border-color: rgba(255, 255, 255, 0.24);
}

[data-testid="stSidebarNav"] a[aria-current="page"] span {
    color: #FFFFFF !important;
    font-weight: 700;
}

[data-testid="stSidebarNavSeparator"] {
    border-color: rgba(255, 255, 255, 0.14) !important;
}

[data-testid="stSidebar"] .stButton > button {
    background: rgba(255, 255, 255, 0.08);
    border: 1px solid rgba(255, 255, 255, 0.22);
    color: #FFFFFF;
    border-radius: 11px;
    font-weight: 600;
}

[data-testid="stSidebar"] .stButton > button:hover {
    background: rgba(34, 145, 199, 0.28);
    border-color: #2291C7;
    color: #FFFFFF;
}

/* Header Banner: Royal Navy -> Ocean Blue -> Cyan Ribbon Gradient */
.fw-hero {
    background: linear-gradient(122deg, #151E54 0%, #1F2C74 44%, #2067A7 78%, #2291C7 100%);
    color: #FFFFFF;
    padding: 1.45rem 1.85rem;
    border-radius: 22px;
    margin-bottom: 1.4rem;
    border: 1px solid rgba(255, 255, 255, 0.16);
    box-shadow: 0 12px 30px rgba(31, 44, 116, 0.16);
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 1.15rem;
    position: relative;
    overflow: hidden;
}

.fw-hero::after {
    content: "";
    position: absolute;
    left: 0;
    right: 0;
    bottom: 0;
    height: 3px;
    background: linear-gradient(90deg, #2291C7 0%, #7ED4F5 50%, #2067A7 100%);
}

.fw-hero-eyebrow {
    font-size: 0.69rem;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.16em;
    color: #AEE2F7;
    margin-bottom: 0.3rem;
}

.fw-hero h1 {
    margin: 0;
    font-size: 1.78rem;
    font-weight: 800;
    letter-spacing: -0.02em;
    line-height: 1.18;
    color: #FFFFFF !important;
}

.fw-hero p {
    margin: 0.35rem 0 0 0;
    font-size: 0.91rem;
    line-height: 1.48;
    color: #DCEEF9;
    max-width: 680px;
}

.fw-hero > div:first-child {
    flex: 1 1 380px;
    min-width: 0;
}

.fw-hero-right {
    display: flex;
    flex-direction: column;
    align-items: flex-end;
    flex-shrink: 0;
    gap: 0.5rem;
}

.fw-hero-logo-chip {
    background: #FFFFFF;
    border-radius: 13px;
    padding: 0.45rem 0.85rem;
    box-shadow: 0 6px 18px rgba(18, 26, 74, 0.22);
    display: inline-flex;
    align-items: center;
    justify-content: center;
}

.fw-hero-logo-chip img {
    height: 36px;
    width: auto;
    display: block;
}

/* Badges */
.fw-badge {
    display: inline-flex;
    align-items: center;
    padding: 0.28rem 0.78rem;
    border-radius: 999px;
    font-size: 0.72rem;
    font-weight: 700;
    letter-spacing: 0.04em;
    text-transform: uppercase;
}

.fw-badge-light {
    background: rgba(255, 255, 255, 0.15);
    color: #F1F8FD;
    border: 1px solid rgba(255, 255, 255, 0.28);
}

.fw-badge-green {
    background: #E8F7F3;
    color: #0B6B52;
    border: 1px solid #B2E4D6;
}

.fw-badge-red {
    background: #FCEEEF;
    color: #9E2129;
    border: 1px solid #F3C4C7;
}

.fw-badge-amber {
    background: #FEF5E7;
    color: #9A5D0A;
    border: 1px solid #F4D7A5;
}

.fw-badge-blue {
    background: #EAF5FC;
    color: #16528A;
    border: 1px solid #B8DDF3;
}

/* Soft Rounded KPI Cards */
.fw-kpi {
    background: #FFFFFF;
    border: 1px solid #DCE4F0;
    border-radius: 20px;
    padding: 1.25rem 1.4rem 1.18rem 1.4rem;
    box-shadow: 0 6px 20px rgba(31, 44, 116, 0.045);
    height: 100%;
    position: relative;
    overflow: hidden;
    transition: transform 0.18s ease, box-shadow 0.18s ease, border-color 0.18s ease;
}

.fw-kpi::before {
    content: "";
    position: absolute;
    top: 0;
    left: 20px;
    right: 20px;
    height: 3.5px;
    border-radius: 0 0 6px 6px;
    background: linear-gradient(90deg, #1F2C74, #2291C7);
}

.fw-kpi:hover {
    transform: translateY(-2px);
    box-shadow: 0 12px 26px rgba(31, 44, 116, 0.09);
    border-color: #BDD2E9;
}

.fw-kpi.accent-green::before { background: linear-gradient(90deg, #0D8A6A, #2BB694); }
.fw-kpi.accent-red::before   { background: linear-gradient(90deg, #C8333C, #E05A62); }
.fw-kpi.accent-amber::before { background: linear-gradient(90deg, #C97A10, #E69D35); }
.fw-kpi.accent-navy::before  { background: linear-gradient(90deg, #1F2C74, #3B4FA3); }
.fw-kpi.accent-blue::before  { background: linear-gradient(90deg, #2067A7, #2291C7); }

.fw-kpi-label {
    font-size: 0.72rem;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.09em;
    color: #6B7280;
    margin-top: 0.15rem;
    margin-bottom: 0.5rem;
}

.fw-kpi-value {
    font-size: 1.62rem;
    font-weight: 800;
    font-variant-numeric: tabular-nums;
    color: #1F2C74;
    line-height: 1.18;
    letter-spacing: -0.02em;
}

.fw-kpi-sub {
    font-size: 0.8rem;
    color: #5A6474;
    margin-top: 0.5rem;
    padding-top: 0.48rem;
    border-top: 1px solid #EEF2F8;
}

.fw-kpi-sub.pos  { color: #0D8A6A; font-weight: 600; }
.fw-kpi-sub.neg  { color: #C8333C; font-weight: 600; }
.fw-kpi-sub.warn { color: #C97A10; font-weight: 600; }

/* Standard Soft Cards */
.fw-card {
    background: #FFFFFF;
    border: 1px solid #DCE4F0;
    border-radius: 20px;
    padding: 1.3rem 1.5rem;
    box-shadow: 0 6px 20px rgba(31, 44, 116, 0.04);
    margin-bottom: 1.05rem;
}

.fw-card-title {
    font-size: 1.03rem;
    font-weight: 700;
    color: #1F2C74;
    margin: 0 0 0.8rem 0;
    padding-bottom: 0.55rem;
    border-bottom: 1px solid #EEF2F8;
}

/* Insight Alert Cards */
.fw-insight {
    background: #FFFFFF;
    border: 1px solid #DCE4F0;
    border-left: 4px solid #2291C7;
    border-radius: 18px;
    padding: 1.1rem 1.25rem;
    margin-bottom: 0.85rem;
    box-shadow: 0 4px 16px rgba(31, 44, 116, 0.035);
}

.fw-insight.critical { border-left-color: #C8333C; background: #FFFCFC; }
.fw-insight.warning  { border-left-color: #C97A10; background: #FFFEFA; }
.fw-insight.positive { border-left-color: #0D8A6A; background: #FBFFFD; }
.fw-insight.info     { border-left-color: #2067A7; background: #FCFDFF; }

.fw-insight-title {
    font-weight: 700;
    color: #1F2C74;
    font-size: 0.97rem;
}

.fw-insight-body {
    color: #3D4859;
    font-size: 0.89rem;
    line-height: 1.55;
    margin: 0.35rem 0 0.48rem 0;
}

.fw-insight-trigger {
    font-size: 0.76rem;
    color: #6B7280;
    padding-top: 0.4rem;
    border-top: 1px solid #F0F4FA;
    font-weight: 500;
}

/* Progress Bars */
.fw-progress-track {
    width: 100%;
    height: 10px;
    background: #E7EEF7;
    border-radius: 999px;
    overflow: hidden;
    margin: 0.5rem 0;
}

.fw-progress-fill {
    height: 100%;
    border-radius: 999px;
    transition: width 0.3s ease;
}

/* Disclaimer Banner */
.fw-disclaimer {
    background: #EAF5FC;
    border: 1px solid #B8DDF3;
    color: #1B4270;
    border-radius: 16px;
    padding: 0.78rem 1.15rem;
    font-size: 0.8rem;
    line-height: 1.5;
    margin-top: 1.4rem;
}

/* Empty State */
.fw-empty {
    background: #FFFFFF;
    border: 1.5px dashed #BDD0E6;
    border-radius: 22px;
    padding: 2.4rem 1.6rem;
    text-align: center;
    margin: 1rem 0;
}

.fw-empty h3 {
    color: #1F2C74 !important;
    margin: 0.45rem 0;
    font-size: 1.24rem;
}

.fw-empty p {
    color: #5A6474;
    font-size: 0.91rem;
    line-height: 1.55;
    margin: 0 auto 0.5rem auto;
    max-width: 540px;
}

/* Buttons */
.stButton > button {
    border-radius: 12px;
    font-weight: 600;
    border: 1px solid #CFD9E8;
    transition: all 0.18s ease;
}

.stButton > button[kind="primary"] {
    background: linear-gradient(98deg, #1F2C74 0%, #2067A7 62%, #2291C7 100%);
    border: none;
    color: #FFFFFF;
    box-shadow: 0 4px 14px rgba(32, 103, 167, 0.28);
}

.stButton > button[kind="primary"]:hover {
    background: linear-gradient(98deg, #182361 0%, #1B5A93 62%, #1C82B5 100%);
    transform: translateY(-1px);
    box-shadow: 0 6px 18px rgba(32, 103, 167, 0.34);
}

.stDownloadButton > button {
    border-radius: 12px;
    border: 1px solid #C6D4E6;
    background: #FFFFFF;
    color: #1F2C74;
    font-weight: 600;
}

.stDownloadButton > button:hover {
    border-color: #2291C7;
    background: #EAF5FC;
    color: #1F2C74;
}

/* Tabs */
.stTabs [data-baseweb="tab-list"] {
    gap: 0.45rem;
    background: #FFFFFF;
    padding: 0.4rem;
    border-radius: 15px;
    border: 1px solid #DCE4F0;
    box-shadow: 0 3px 12px rgba(31, 44, 116, 0.03);
}

.stTabs [data-baseweb="tab"] {
    border-radius: 10px;
    font-weight: 600;
    font-size: 0.88rem;
    padding: 0.48rem 1rem;
    color: #5A6474;
}

.stTabs [aria-selected="true"] {
    background: linear-gradient(98deg, #1F2C74 0%, #2067A7 100%) !important;
    color: #FFFFFF !important;
    box-shadow: 0 3px 10px rgba(31, 44, 116, 0.22);
}

/* Forms, Tables, Expanders & Metrics */
div[data-testid="stForm"] {
    background: #FFFFFF;
    border: 1px solid #DCE4F0;
    border-radius: 20px;
    padding: 1.45rem 1.55rem;
    box-shadow: 0 6px 20px rgba(31, 44, 116, 0.04);
}

div[data-testid="stDataFrame"] {
    border-radius: 14px;
    overflow: hidden;
    border: 1px solid #DCE4F0;
}

div[data-testid="stExpander"] {
    background: #FFFFFF;
    border: 1px solid #DCE4F0;
    border-radius: 18px;
    overflow: hidden;
}

div[data-testid="stMetric"] {
    background: #FFFFFF;
    border: 1px solid #DCE4F0;
    border-radius: 16px;
    padding: 0.9rem 1.1rem;
    box-shadow: 0 4px 12px rgba(31, 44, 116, 0.035);
}

div[data-testid="stMetricValue"] {
    color: #1F2C74;
    font-weight: 800;
}

/* Sidebar Brand Card with MOURI TECH Logo */
.fw-sidebar-brand {
    padding: 0.4rem 0.25rem 0.95rem 0.25rem;
    border-bottom: 1px solid rgba(255, 255, 255, 0.14);
    margin-bottom: 0.75rem;
    text-align: center;
}

.fw-sidebar-logo-box {
    background: #FFFFFF;
    border-radius: 14px;
    padding: 0.65rem 0.9rem;
    box-shadow: 0 6px 18px rgba(10, 15, 45, 0.28);
    margin-bottom: 0.65rem;
}

.fw-sidebar-logo-box img {
    width: 100%;
    max-width: 185px;
    height: auto;
    display: block;
    margin: 0 auto;
}

.fw-sidebar-brand h2 {
    margin: 0;
    font-size: 1.08rem;
    font-weight: 800;
    color: #FFFFFF !important;
    letter-spacing: -0.01em;
}

.fw-sidebar-brand p {
    margin: 0.15rem 0 0 0;
    font-size: 0.72rem;
    text-transform: uppercase;
    letter-spacing: 0.12em;
    color: #8CD3F2 !important;
    font-weight: 600;
}

.fw-sidebar-user {
    background: rgba(255, 255, 255, 0.08);
    border: 1px solid rgba(34, 145, 199, 0.35);
    border-radius: 13px;
    padding: 0.65rem 0.85rem;
    margin-top: 0.9rem;
    margin-bottom: 0.5rem;
    font-size: 0.8rem;
    color: #EAF5FC !important;
}

.fw-sidebar-note {
    background: rgba(255, 255, 255, 0.05);
    border: 1px solid rgba(255, 255, 255, 0.13);
    border-radius: 13px;
    padding: 0.75rem 0.85rem;
    font-size: 0.74rem;
    color: #CFDDF2 !important;
    margin-top: 0.75rem;
    line-height: 1.48;
}

.fw-sidebar-note strong {
    color: #9DD9F5 !important;
}

/* Semantic card text classes (automatically adapt to Light & Dark Mode) */
.fw-item-title {
    color: #1F2C74;
    font-size: 1.02rem;
    font-weight: 700;
}

.fw-item-meta {
    font-size: 0.86rem;
    color: #3D4859;
    margin-top: 0.42rem;
}

.fw-item-foot {
    font-size: 0.8rem;
    color: #5A6474;
}

.fw-item-note {
    font-size: 0.79rem;
    color: #6B7280;
    margin-top: 0.35rem;
}

.fw-item-pace {
    font-size: 0.79rem;
    color: #2067A7;
    font-weight: 600;
    margin-top: 0.35rem;
}

.fw-text-pos {
    color: #0D8A6A;
}

.fw-text-neg {
    color: #C8333C;
}

/* Floating AI Financial Advisor Chat Bubble (session-safe Streamlit button) */
.st-key-fw_chat_bubble_wrap {
    position: fixed !important;
    bottom: 26px !important;
    right: 28px !important;
    z-index: 9999 !important;
    width: auto !important;
    max-width: fit-content !important;
}

.st-key-fw_chat_bubble_wrap .stButton > button {
    background: linear-gradient(115deg, #1F2C74 0%, #2067A7 55%, #2291C7 100%) !important;
    color: #FFFFFF !important;
    border: 2px solid rgba(255, 255, 255, 0.85) !important;
    border-radius: 999px !important;
    padding: 0.72rem 1.28rem !important;
    font-size: 0.92rem !important;
    font-weight: 700 !important;
    letter-spacing: 0.01em !important;
    box-shadow: 0 10px 28px rgba(31, 44, 116, 0.34), 0 0 0 4px rgba(34, 145, 199, 0.16) !important;
    transition: transform 0.2s ease, box-shadow 0.2s ease !important;
    white-space: nowrap !important;
}

.st-key-fw_chat_bubble_wrap .stButton > button:hover {
    transform: translateY(-3px) scale(1.03) !important;
    box-shadow: 0 14px 34px rgba(31, 44, 116, 0.42), 0 0 0 6px rgba(34, 145, 199, 0.24) !important;
    background: linear-gradient(115deg, #182361 0%, #1B5A93 55%, #1E89BE 100%) !important;
}
</style>
"""


def render_hero(title: str, subtitle: str, badge_text: str = "") -> str:
    """Return HTML for a clean MOURI TECH themed header banner (logo sits in top-left sidebar)."""
    badge_html = (
        f'<span class="fw-badge fw-badge-light">{escape_html(badge_text)}</span>'
        if badge_text
        else ""
    )
    return (
        f'<div class="fw-hero">'
        f'<div>'
        f'<div class="fw-hero-eyebrow">MOURI TECH&reg; &bull; FinWise AI</div>'
        f'<h1>{escape_html(title)}</h1>'
        f'<p>{escape_html(subtitle)}</p>'
        f'</div>'
        f'<div class="fw-hero-right">{badge_html}</div>'
        f'</div>'
    )


def render_kpi_card(
    label: str,
    value: str,
    subtitle: str = "",
    accent: str = "blue",
    sub_class: str = "",
) -> str:
    """Return HTML for a styled KPI dashboard card."""
    sub_html = (
        f'<div class="fw-kpi-sub {escape_html(sub_class)}">{escape_html(subtitle)}</div>'
        if subtitle
        else ""
    )
    return (
        f'<div class="fw-kpi accent-{escape_html(accent)}">'
        f'<div class="fw-kpi-label">{escape_html(label)}</div>'
        f'<div class="fw-kpi-value">{escape_html(value)}</div>'
        f"{sub_html}"
        f"</div>"
    )


def render_progress_bar(pct: float, color: str = "#2067A7") -> str:
    """Return HTML for a crisp rounded progress bar."""
    try:
        num = float(pct)
    except (TypeError, ValueError):
        num = 0.0
    if math.isnan(num) or math.isinf(num):
        num = 0.0
    clamped = max(0.0, min(100.0, num))
    return (
        f'<div class="fw-progress-track">'
        f'<div class="fw-progress-fill" style="width:{clamped:.1f}%;background:{color};"></div>'
        f"</div>"
    )


def render_insight_card(insight: dict[str, Any]) -> str:
    """Return HTML for an AI/rule-based financial insight card."""
    severity = insight.get("severity", "info")
    badge_map = {
        "critical": ("fw-badge-red", "Overspending Alert"),
        "warning": ("fw-badge-amber", "Attention Needed"),
        "positive": ("fw-badge-green", "Positive Signal"),
        "info": ("fw-badge-blue", "Insight"),
    }
    badge_cls, badge_label = badge_map.get(severity, badge_map["info"])
    return (
        f'<div class="fw-insight {escape_html(severity)}">'
        f'<div style="display:flex;justify-content:space-between;align-items:center;gap:0.5rem;flex-wrap:wrap;margin-bottom:0.3rem;">'
        f'<span class="fw-insight-title">{escape_html(insight.get("title", ""))}</span>'
        f'<span class="fw-badge {badge_cls}">{escape_html(badge_label)}</span>'
        f"</div>"
        f'<div class="fw-insight-body">{escape_html(insight.get("recommendation", ""))}</div>'
        f'<div class="fw-insight-trigger">Trigger: {escape_html(insight.get("trigger", ""))}</div>'
        f"</div>"
    )


def render_empty_state(icon: str, title: str, message: str) -> str:
    """Return HTML for an attractive empty-database or empty-filter card."""
    return (
        f'<div class="fw-empty">'
        f'<div style="font-size:2.1rem;">{icon}</div>'
        f"<h3>{escape_html(title)}</h3>"
        f"<p>{escape_html(message)}</p>"
        f"</div>"
    )


def style_plotly_fig(fig: Any, height: int = 340, title: str = "") -> Any:
    """Apply consistent MOURI TECH royal-navy/ocean/cyan styling to Plotly figures."""
    fig.update_layout(
        title=dict(
            text=title,
            font=dict(size=15, color="#1F2C74", family="Plus Jakarta Sans, sans-serif"),
            x=0.01,
        )
        if title
        else None,
        height=height,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(255,255,255,0.96)",
        font=dict(family="Plus Jakarta Sans, sans-serif", color="#3D4859", size=12),
        margin=dict(l=20, r=20, t=46 if title else 24, b=24),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="right",
            x=1.0,
            title=None,
        ),
        hoverlabel=dict(bgcolor="#1F2C74", font_color="#FFFFFF", font_size=12, bordercolor="#2291C7"),
    )
    fig.update_xaxes(showgrid=False, linecolor="#DCE4F0", tickfont=dict(color="#5A6474"))
    fig.update_yaxes(gridcolor="#EEF2F8", zerolinecolor="#CBD5E1", tickfont=dict(color="#5A6474"))
    return fig
