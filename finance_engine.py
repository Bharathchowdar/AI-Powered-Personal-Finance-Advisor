"""Deterministic financial calculation engine and CSV validation pipeline."""

from __future__ import annotations

import io
from datetime import date
from decimal import Decimal
from typing import Any

import numpy as np
import pandas as pd

from utils import (
    EXPENSE_CATEGORIES,
    REQUIRED_CSV_COLUMNS,
    month_key_from_date,
    month_label,
    round_money,
    to_decimal,
    validate_transaction_fields,
)


# ---------------------------------------------------------------------------
# Core Financial Metrics
# ---------------------------------------------------------------------------
def _decimal_sum(series: pd.Series) -> Decimal:
    """Accurately sum a numeric Series using Decimal rounding."""
    if series.empty:
        return Decimal("0.00")
    total = Decimal("0.00")
    for val in series.dropna():
        total += to_decimal(val)
    return total.quantize(Decimal("0.01"))


def filter_df_by_month(df: pd.DataFrame, month_key: str) -> pd.DataFrame:
    """Filter a transactions DataFrame to a specific YYYY-MM month."""
    if df.empty or "date" not in df.columns:
        return df.iloc[0:0].copy() if not df.empty else df.copy()
    mask = df["date"].astype(str).str.startswith(month_key)
    return df.loc[mask].copy()


def filter_df_by_date_range(
    df: pd.DataFrame,
    start_date: str | None = None,
    end_date: str | None = None,
) -> pd.DataFrame:
    """Filter transactions inclusively between start_date and end_date (ISO strings)."""
    if df.empty:
        return df.copy()
    result = df
    if start_date:
        result = result.loc[result["date"].astype(str) >= str(start_date)]
    if end_date:
        result = result.loc[result["date"].astype(str) <= str(end_date)]
    return result.copy()


def calculate_summary(df: pd.DataFrame) -> dict[str, Any]:
    """Calculate total income, total expenses, net balance, and estimated surplus rate.

    Handles empty DataFrames and zero income safely without division by zero.
    """
    if df.empty:
        return {
            "total_income": 0.0,
            "total_expenses": 0.0,
            "net_balance": 0.0,
            "surplus_rate": None,  # None when income is zero
            "expense_ratio": None,  # None when income is zero
            "income_count": 0,
            "expense_count": 0,
            "total_transactions": 0,
        }

    income_df = df.loc[df["type"] == "income"]
    expense_df = df.loc[df["type"] == "expense"]

    dec_income = _decimal_sum(income_df["amount"])
    dec_expenses = _decimal_sum(expense_df["amount"])
    dec_balance = (dec_income - dec_expenses).quantize(Decimal("0.01"))

    if dec_income > 0:
        surplus_rate = round(float((dec_balance / dec_income) * Decimal("100")), 1)
        expense_ratio = round(float((dec_expenses / dec_income) * Decimal("100")), 1)
    else:
        surplus_rate = None
        expense_ratio = None

    return {
        "total_income": float(dec_income),
        "total_expenses": float(dec_expenses),
        "net_balance": float(dec_balance),
        "surplus_rate": surplus_rate,
        "expense_ratio": expense_ratio,
        "income_count": int(len(income_df)),
        "expense_count": int(len(expense_df)),
        "total_transactions": int(len(df)),
    }


def calculate_category_breakdown(
    df: pd.DataFrame,
    tx_type: str = "expense",
) -> pd.DataFrame:
    """Aggregate transactions by category with exact totals, counts, and percentage share."""
    columns = ["category", "amount", "count", "share_pct"]
    if df.empty:
        return pd.DataFrame(columns=columns)

    subset = df.loc[df["type"] == tx_type]
    if subset.empty:
        return pd.DataFrame(columns=columns)

    grouped = (
        subset.groupby("category", as_index=False)
        .agg(amount=("amount", "sum"), count=("id", "count") if "id" in subset.columns else ("amount", "count"))
    )
    grouped["amount"] = grouped["amount"].apply(round_money)
    total = _decimal_sum(grouped["amount"])
    if total > 0:
        grouped["share_pct"] = grouped["amount"].apply(
            lambda x: round(float((to_decimal(x) / total) * Decimal("100")), 1)
        )
    else:
        grouped["share_pct"] = 0.0

    return grouped.sort_values(by="amount", ascending=False).reset_index(drop=True)


def get_highest_spending_category(df: pd.DataFrame) -> dict[str, Any] | None:
    """Return the single highest expense category summary, or None if no expenses exist."""
    breakdown = calculate_category_breakdown(df, tx_type="expense")
    if breakdown.empty:
        return None
    top = breakdown.iloc[0]
    return {
        "category": str(top["category"]),
        "amount": float(top["amount"]),
        "count": int(top["count"]),
        "share_pct": float(top["share_pct"]),
    }


def calculate_monthly_trends(df: pd.DataFrame) -> pd.DataFrame:
    """Return month-by-month income, expenses, net balance, and surplus rate."""
    columns = ["month", "month_label", "income", "expenses", "net_balance", "surplus_rate"]
    if df.empty:
        return pd.DataFrame(columns=columns)

    work = df.copy()
    work["month"] = work["date"].astype(str).str.slice(0, 7)

    pivot = (
        work.pivot_table(
            index="month",
            columns="type",
            values="amount",
            aggfunc="sum",
            fill_value=0.0,
        )
        .reset_index()
        .sort_values("month")
    )

    if "income" not in pivot.columns:
        pivot["income"] = 0.0
    if "expense" not in pivot.columns:
        pivot["expense"] = 0.0

    rows: list[dict[str, Any]] = []
    for _, r in pivot.iterrows():
        inc = to_decimal(r["income"])
        exp = to_decimal(r["expense"])
        net = inc - exp
        rate = round(float((net / inc) * Decimal("100")), 1) if inc > 0 else None
        m = str(r["month"])
        rows.append(
            {
                "month": m,
                "month_label": month_label(m),
                "income": float(inc),
                "expenses": float(exp),
                "net_balance": float(net),
                "surplus_rate": rate,
            }
        )
    return pd.DataFrame(rows, columns=columns)


def calculate_daily_spending_trend(df: pd.DataFrame) -> pd.DataFrame:
    """Return daily expense totals and cumulative spending for trend charts."""
    columns = ["date", "expenses", "cumulative_expenses"]
    if df.empty:
        return pd.DataFrame(columns=columns)
    exp = df.loc[df["type"] == "expense"]
    if exp.empty:
        return pd.DataFrame(columns=columns)
    daily = (
        exp.groupby("date", as_index=False)["amount"]
        .sum()
        .rename(columns={"amount": "expenses"})
        .sort_values("date")
    )
    daily["expenses"] = daily["expenses"].apply(round_money)
    daily["cumulative_expenses"] = np.round(np.cumsum(daily["expenses"].to_numpy(dtype=float)), 2)
    return daily.reset_index(drop=True)


# ---------------------------------------------------------------------------
# Budget Utilization Calculations
# ---------------------------------------------------------------------------
def calculate_budget_status(
    transactions_df: pd.DataFrame,
    budgets_df: pd.DataFrame,
    month_key: str,
) -> pd.DataFrame:
    """Compute per-category budget vs actual spending status for a given month.

    Zero or missing budget limits return utilization_pct = None and status = 'Not set'
    (never divides by zero).
    """
    month_tx = filter_df_by_month(transactions_df, month_key)
    expense_df = month_tx.loc[month_tx["type"] == "expense"] if not month_tx.empty else pd.DataFrame()

    actual_by_cat: dict[str, Decimal] = {}
    if not expense_df.empty:
        for cat, grp in expense_df.groupby("category"):
            actual_by_cat[str(cat)] = _decimal_sum(grp["amount"])

    budget_by_cat: dict[str, Decimal] = {}
    if not budgets_df.empty:
        mb = budgets_df.loc[budgets_df["month"] == month_key] if "month" in budgets_df.columns else budgets_df
        for _, row in mb.iterrows():
            budget_by_cat[str(row["category"])] = to_decimal(row["budget_limit"])

    rows: list[dict[str, Any]] = []
    for cat in EXPENSE_CATEGORIES:
        limit = budget_by_cat.get(cat, Decimal("0.00"))
        actual = actual_by_cat.get(cat, Decimal("0.00"))
        if limit > 0:
            remaining = limit - actual
            overspent = max(Decimal("0.00"), actual - limit)
            utilization_pct = round(float((actual / limit) * Decimal("100")), 1)
            if actual > limit:
                status = "Exceeded"
            elif utilization_pct >= 80.0:
                status = "Near Limit"
            else:
                status = "On Track"
        else:
            remaining = None
            overspent = Decimal("0.00")
            utilization_pct = None
            status = "Not set"

        rows.append(
            {
                "category": cat,
                "budget_limit": float(limit),
                "actual_spending": float(actual),
                "remaining": float(remaining) if remaining is not None else None,
                "overspent": float(overspent),
                "utilization_pct": utilization_pct,
                "status": status,
            }
        )

    return pd.DataFrame(rows)


def calculate_overall_budget_summary(budget_status_df: pd.DataFrame) -> dict[str, Any]:
    """Summarize total budgeted limit, total spending against set budgets, and utilization."""
    if budget_status_df.empty:
        return {
            "total_budget": 0.0,
            "spent_in_budgeted": 0.0,
            "total_remaining": None,
            "total_overspent": 0.0,
            "utilization_pct": None,
            "exceeded_count": 0,
            "near_limit_count": 0,
            "configured_categories": 0,
        }

    configured = budget_status_df.loc[budget_status_df["budget_limit"] > 0]
    total_budget = _decimal_sum(configured["budget_limit"])
    spent_in_budgeted = _decimal_sum(configured["actual_spending"])
    total_overspent = _decimal_sum(configured["overspent"])

    if total_budget > 0:
        util = round(float((spent_in_budgeted / total_budget) * Decimal("100")), 1)
        remaining = float(total_budget - spent_in_budgeted)
    else:
        util = None
        remaining = None

    return {
        "total_budget": float(total_budget),
        "spent_in_budgeted": float(spent_in_budgeted),
        "total_remaining": remaining,
        "total_overspent": float(total_overspent),
        "utilization_pct": util,
        "exceeded_count": int((configured["status"] == "Exceeded").sum()),
        "near_limit_count": int((configured["status"] == "Near Limit").sum()),
        "configured_categories": int(len(configured)),
    }


# ---------------------------------------------------------------------------
# Savings Goal Calculations
# ---------------------------------------------------------------------------
def calculate_savings_goal_progress(
    saved_amount: Any,
    target_amount: Any,
    target_date_str: str | None = None,
    today: date | None = None,
) -> dict[str, Any]:
    """Compute progress %, remaining amount, and optional monthly pace toward a goal."""
    dec_saved = to_decimal(saved_amount)
    dec_target = to_decimal(target_amount)

    if dec_target <= 0:
        return {
            "progress_pct": None,
            "capped_pct": 0.0,
            "remaining": 0.0,
            "is_completed": False,
            "months_left": None,
            "suggested_monthly_save": None,
        }

    progress_pct = round(float((dec_saved / dec_target) * Decimal("100")), 1)
    remaining = max(Decimal("0.00"), dec_target - dec_saved)
    is_completed = dec_saved >= dec_target

    months_left: int | None = None
    suggested_monthly: float | None = None
    if target_date_str:
        ref = today or date.today()
        try:
            tgt = date.fromisoformat(str(target_date_str)[:10])
            days_left = (tgt - ref).days
            months_left = max(0, (tgt.year - ref.year) * 12 + (tgt.month - ref.month))
            if not is_completed:
                if months_left >= 1:
                    suggested_monthly = float((remaining / Decimal(months_left)).quantize(Decimal("0.01")))
                elif days_left >= 0:
                    suggested_monthly = float(remaining)
        except ValueError:
            months_left = None

    return {
        "progress_pct": progress_pct,
        "capped_pct": min(100.0, max(0.0, progress_pct)),
        "remaining": float(remaining),
        "is_completed": is_completed,
        "months_left": months_left,
        "suggested_monthly_save": suggested_monthly,
    }


def calculate_overall_savings_summary(goals_df: pd.DataFrame) -> dict[str, Any]:
    """Aggregate explicitly recorded savings across all goals."""
    if goals_df.empty:
        return {
            "total_target": 0.0,
            "total_saved": 0.0,
            "total_remaining": 0.0,
            "overall_progress_pct": None,
            "goal_count": 0,
            "completed_count": 0,
        }

    total_target = _decimal_sum(goals_df["target_amount"])
    total_saved = _decimal_sum(goals_df["saved_amount"])
    total_remaining = max(Decimal("0.00"), total_target - total_saved)
    progress_pct = (
        round(float((total_saved / total_target) * Decimal("100")), 1)
        if total_target > 0
        else None
    )
    completed = sum(
        1 for _, r in goals_df.iterrows() if to_decimal(r["saved_amount"]) >= to_decimal(r["target_amount"])
    )

    return {
        "total_target": float(total_target),
        "total_saved": float(total_saved),
        "total_remaining": float(total_remaining),
        "overall_progress_pct": progress_pct,
        "goal_count": int(len(goals_df)),
        "completed_count": int(completed),
    }


# ---------------------------------------------------------------------------
# CSV Validation & Parsing Pipeline
# ---------------------------------------------------------------------------
def build_sample_csv_template() -> str:
    """Return a clean downloadable CSV template header with example rows."""
    return (
        "date,type,category,amount,description\n"
        "2026-12-01,income,Salary,50000,Monthly salary credit\n"
        "2026-12-02,expense,Rent,15000,Apartment rent\n"
        "2026-12-04,expense,Food,1850,Grocery shopping\n"
    )


def validate_csv_dataframe(
    raw_df: pd.DataFrame,
    existing_fingerprints: set[str] | None = None,
    default_type: str | None = None,
) -> dict[str, Any]:
    """Validate an uploaded CSV DataFrame thoroughly without silently dropping rows.

    Returns a dictionary containing:
    - missing_columns: list[str]
    - valid_rows: list[dict] (unique, non-duplicate valid rows ready to import)
    - duplicate_rows: list[dict] (valid syntax, but duplicate of DB or earlier CSV row)
    - invalid_rows: list[dict] (with row_number, raw fields, and explicit error message)
    - preview_df: pd.DataFrame (annotated row-by-row summary)
    """
    existing_fps = existing_fingerprints or set()

    # Normalize column header names
    col_map = {str(c).strip().lower(): c for c in raw_df.columns}
    expected_cols = (
        ["date", "category", "amount", "description"]
        if default_type
        else list(REQUIRED_CSV_COLUMNS)
    )
    missing = [c for c in expected_cols if c not in col_map]
    if missing:
        return {
            "missing_columns": missing,
            "valid_rows": [],
            "duplicate_rows": [],
            "invalid_rows": [],
            "preview_df": pd.DataFrame(),
        }

    valid_rows: list[dict[str, Any]] = []
    duplicate_rows: list[dict[str, Any]] = []
    invalid_rows: list[dict[str, Any]] = []
    seen_fps: set[str] = set()
    preview_records: list[dict[str, Any]] = []

    for idx, row in raw_df.iterrows():
        row_num = int(idx) + 2  # Account for 1-based indexing + header row
        raw_date = "" if pd.isna(row[col_map["date"]]) else str(row[col_map["date"]]).strip()
        raw_type = (
            default_type
            if default_type and "type" not in col_map
            else ("" if pd.isna(row[col_map["type"]]) else str(row[col_map["type"]]).strip())
        )
        raw_cat = "" if pd.isna(row[col_map["category"]]) else str(row[col_map["category"]]).strip()
        raw_amt = "" if pd.isna(row[col_map["amount"]]) else str(row[col_map["amount"]]).strip()
        raw_desc = (
            "" if pd.isna(row[col_map["description"]]) else str(row[col_map["description"]]).strip()
        )

        # Skip completely blank trailing lines silently
        if not any([raw_date, raw_type if not default_type else "", raw_cat, raw_amt, raw_desc]):
            continue

        try:
            clean = validate_transaction_fields(raw_date, raw_type, raw_cat, raw_amt, raw_desc)
        except ValueError as exc:
            err_msg = str(exc)
            invalid_rec = {
                "row_number": row_num,
                "date": raw_date,
                "type": raw_type,
                "category": raw_cat,
                "amount": raw_amt,
                "description": raw_desc,
                "error": err_msg,
            }
            invalid_rows.append(invalid_rec)
            preview_records.append(
                {
                    "row": row_num,
                    "status": "Invalid",
                    "date": raw_date,
                    "type": raw_type,
                    "category": raw_cat,
                    "amount": raw_amt,
                    "description": raw_desc,
                    "message": err_msg,
                }
            )
            continue

        fp = clean["fingerprint"]
        if fp in existing_fps:
            dup_rec = {**clean, "row_number": row_num, "reason": "Already exists in database"}
            duplicate_rows.append(dup_rec)
            preview_records.append(
                {
                    "row": row_num,
                    "status": "Duplicate (DB)",
                    "date": clean["date"],
                    "type": clean["type"],
                    "category": clean["category"],
                    "amount": f"{clean['amount']:.2f}",
                    "description": clean["description"],
                    "message": "Duplicate of an existing saved transaction",
                }
            )
        elif fp in seen_fps:
            dup_rec = {**clean, "row_number": row_num, "reason": "Duplicate row inside CSV"}
            duplicate_rows.append(dup_rec)
            preview_records.append(
                {
                    "row": row_num,
                    "status": "Duplicate (CSV)",
                    "date": clean["date"],
                    "type": clean["type"],
                    "category": clean["category"],
                    "amount": f"{clean['amount']:.2f}",
                    "description": clean["description"],
                    "message": "Repeated row inside uploaded CSV file",
                }
            )
        else:
            seen_fps.add(fp)
            valid_rec = {**clean, "row_number": row_num}
            valid_rows.append(valid_rec)
            preview_records.append(
                {
                    "row": row_num,
                    "status": "Valid",
                    "date": clean["date"],
                    "type": clean["type"],
                    "category": clean["category"],
                    "amount": f"{clean['amount']:.2f}",
                    "description": clean["description"],
                    "message": "Ready to import",
                }
            )

    return {
        "missing_columns": [],
        "valid_rows": valid_rows,
        "duplicate_rows": duplicate_rows,
        "invalid_rows": invalid_rows,
        "preview_df": pd.DataFrame(preview_records),
    }


def parse_csv_bytes(file_bytes: bytes) -> pd.DataFrame:
    """Decode uploaded CSV bytes safely into a string-typed DataFrame."""
    if not file_bytes or not file_bytes.strip():
        raise ValueError("Uploaded CSV file is empty.")
    text: str | None = None
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            text = file_bytes.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        raise ValueError("Could not decode CSV file. Save the file as UTF-8 and retry.")
    try:
        df = pd.read_csv(io.StringIO(text), dtype=str, keep_default_na=False)
    except Exception as exc:
        raise ValueError(f"Could not parse CSV structure: {exc}") from exc
    if df.empty and len(df.columns) == 0:
        raise ValueError("Uploaded CSV file has no headers or rows.")
    return df


def dataframe_to_csv_bytes(df: pd.DataFrame, columns: list[str] | None = None) -> bytes:
    """Export a DataFrame as UTF-8 CSV bytes."""
    export_df = df[columns].copy() if columns else df.copy()
    return export_df.to_csv(index=False).encode("utf-8")


def available_months_in_df(df: pd.DataFrame) -> list[str]:
    """Return sorted descending YYYY-MM list from a transactions DataFrame."""
    if df.empty or "date" not in df.columns:
        return []
    months = {month_key_from_date(str(d)) for d in df["date"].dropna() if len(str(d)) >= 7}
    return sorted(months, reverse=True)
