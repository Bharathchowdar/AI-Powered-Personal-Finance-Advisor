"""Automated tests for financial calculations, CSV validation, and AI advisor fallback."""

from __future__ import annotations

from datetime import date
from unittest.mock import patch

import pandas as pd
import pytest

from ai_advisor import (
    _build_safe_ollama_prompt,
    answer_finance_question,
    generate_ollama_chat_reply,
    generate_ollama_explanation,
    generate_rule_based_insights,
)
from finance_engine import (
    calculate_budget_status,
    calculate_category_breakdown,
    calculate_monthly_trends,
    calculate_overall_budget_summary,
    calculate_overall_savings_summary,
    calculate_savings_goal_progress,
    calculate_summary,
    get_highest_spending_category,
    parse_csv_bytes,
    validate_csv_dataframe,
)
from utils import (
    SAMPLE_CSV_PATH,
    format_inr,
    format_pct,
    validate_transaction_fields,
)


def _make_tx_df(rows: list[dict]) -> pd.DataFrame:
    if not rows:
        return pd.DataFrame(columns=["id", "date", "type", "category", "amount", "description"])
    data = []
    for i, r in enumerate(rows, start=1):
        data.append(
            {
                "id": i,
                "date": r["date"],
                "type": r["type"],
                "category": r["category"],
                "amount": float(r["amount"]),
                "description": r.get("description", ""),
            }
        )
    return pd.DataFrame(data)


# ---------------------------------------------------------------------------
# 1-3. Income, Expense & Net Balance Calculations (incl. BRD Acceptance Criteria)
# ---------------------------------------------------------------------------
def test_income_expense_and_net_balance_brd_acceptance():
    """BRD AC: Rs. 40,000 income & Rs. 26,000 expenses => Rs. 14,000 net balance."""
    df = _make_tx_df(
        [
            {"date": "2026-12-01", "type": "income", "category": "Salary", "amount": 40000},
            {"date": "2026-12-02", "type": "expense", "category": "Rent", "amount": 15000},
            {"date": "2026-12-05", "type": "expense", "category": "Food", "amount": 6000},
            {"date": "2026-12-10", "type": "expense", "category": "Utilities", "amount": 5000},
        ]
    )
    summary = calculate_summary(df)
    assert summary["total_income"] == 40000.0
    assert summary["total_expenses"] == 26000.0
    assert summary["net_balance"] == 14000.0
    assert summary["surplus_rate"] == 35.0
    assert summary["expense_ratio"] == 65.0
    assert summary["income_count"] == 1
    assert summary["expense_count"] == 3


def test_zero_income_and_empty_dataframe_handling():
    """Zero income and empty DataFrames must never raise ZeroDivisionError."""
    empty_summary = calculate_summary(pd.DataFrame())
    assert empty_summary["total_income"] == 0.0
    assert empty_summary["total_expenses"] == 0.0
    assert empty_summary["net_balance"] == 0.0
    assert empty_summary["surplus_rate"] is None
    assert empty_summary["expense_ratio"] is None

    expense_only_df = _make_tx_df(
        [{"date": "2026-12-05", "type": "expense", "category": "Food", "amount": 1500}]
    )
    res = calculate_summary(expense_only_df)
    assert res["total_income"] == 0.0
    assert res["total_expenses"] == 1500.0
    assert res["net_balance"] == -1500.0
    assert res["surplus_rate"] is None
    assert res["expense_ratio"] is None


def test_category_breakdown_and_highest_category():
    df = _make_tx_df(
        [
            {"date": "2026-12-02", "type": "expense", "category": "Rent", "amount": 12000},
            {"date": "2026-12-04", "type": "expense", "category": "Food", "amount": 5000},
            {"date": "2026-12-09", "type": "expense", "category": "Food", "amount": 3000},
        ]
    )
    breakdown = calculate_category_breakdown(df, tx_type="expense")
    assert len(breakdown) == 2
    assert breakdown.iloc[0]["category"] == "Rent"
    assert breakdown.iloc[0]["amount"] == 12000.0
    assert breakdown.iloc[0]["share_pct"] == 60.0

    top = get_highest_spending_category(df)
    assert top is not None
    assert top["category"] == "Rent"
    assert top["amount"] == 12000.0
    assert top["share_pct"] == 60.0


def test_monthly_trends_calculation():
    df = _make_tx_df(
        [
            {"date": "2026-11-01", "type": "income", "category": "Salary", "amount": 50000},
            {"date": "2026-11-05", "type": "expense", "category": "Rent", "amount": 20000},
            {"date": "2026-12-01", "type": "income", "category": "Salary", "amount": 50000},
            {"date": "2026-12-05", "type": "expense", "category": "Rent", "amount": 42000},
        ]
    )
    trends = calculate_monthly_trends(df)
    assert list(trends["month"]) == ["2026-11", "2026-12"]
    assert trends.iloc[0]["net_balance"] == 30000.0
    assert trends.iloc[0]["surplus_rate"] == 60.0
    assert trends.iloc[1]["net_balance"] == 8000.0
    assert trends.iloc[1]["surplus_rate"] == 16.0


# ---------------------------------------------------------------------------
# 4. Budget Utilization & Zero-Budget Safety
# ---------------------------------------------------------------------------
def test_budget_utilization_brd_acceptance():
    """BRD AC: Rs. 5,000 budget with Rs. 6,200 spending => 124.0% & Rs. 1,200 overspent."""
    tx_df = _make_tx_df(
        [
            {"date": "2026-12-03", "type": "expense", "category": "Food", "amount": 3200},
            {"date": "2026-12-10", "type": "expense", "category": "Food", "amount": 3000},
            {"date": "2026-12-12", "type": "expense", "category": "Utilities", "amount": 1000},
        ]
    )
    budgets_df = pd.DataFrame(
        [
            {"month": "2026-12", "category": "Food", "budget_limit": 5000.0},
            {"month": "2026-12", "category": "Utilities", "budget_limit": 0.0},
        ]
    )
    status = calculate_budget_status(tx_df, budgets_df, "2026-12")
    food = status.loc[status["category"] == "Food"].iloc[0]
    assert food["budget_limit"] == 5000.0
    assert food["actual_spending"] == 6200.0
    assert food["overspent"] == 1200.0
    assert food["remaining"] == -1200.0
    assert food["utilization_pct"] == 124.0
    assert food["status"] == "Exceeded"

    # Zero budget must return NaN/None and 'Not set' safely (no ZeroDivisionError)
    util_row = status.loc[status["category"] == "Utilities"].iloc[0]
    assert pd.isna(util_row["utilization_pct"])
    assert util_row["status"] == "Not set"
    assert format_pct(util_row["utilization_pct"]) == "Not set"

    overall = calculate_overall_budget_summary(status)
    assert overall["total_budget"] == 5000.0
    assert overall["spent_in_budgeted"] == 6200.0
    assert overall["utilization_pct"] == 124.0
    assert overall["exceeded_count"] == 1


# ---------------------------------------------------------------------------
# 5. Savings Goal Progress
# ---------------------------------------------------------------------------
def test_savings_goal_progress_and_summary():
    prog = calculate_savings_goal_progress(
        saved_amount=25000,
        target_amount=60000,
        target_date_str="2027-12-01",
        today=date(2026, 12, 1),
    )
    assert prog["progress_pct"] == 41.7
    assert prog["remaining"] == 35000.0
    assert prog["is_completed"] is False
    assert prog["months_left"] == 12
    assert prog["suggested_monthly_save"] == round(35000.0 / 12, 2)

    completed = calculate_savings_goal_progress(65000, 60000)
    assert completed["is_completed"] is True
    assert completed["remaining"] == 0.0
    assert completed["capped_pct"] == 100.0

    goals_df = pd.DataFrame(
        [
            {"title": "Laptop", "target_amount": 60000.0, "saved_amount": 25000.0},
            {"title": "Emergency", "target_amount": 40000.0, "saved_amount": 40000.0},
        ]
    )
    summary = calculate_overall_savings_summary(goals_df)
    assert summary["total_target"] == 100000.0
    assert summary["total_saved"] == 65000.0
    assert summary["total_remaining"] == 35000.0
    assert summary["overall_progress_pct"] == 65.0
    assert summary["completed_count"] == 1


# ---------------------------------------------------------------------------
# 6. Currency Formatting & Field Validation
# ---------------------------------------------------------------------------
def test_inr_formatting_and_validation():
    assert format_inr(25000) == "Rs. 25,000.00"
    assert format_inr(125000.5) == "Rs. 1,25,000.50"
    assert format_inr(-1200) == "-Rs. 1,200.00"

    clean = validate_transaction_fields("15-12-2026", "EXPENSE", "food", "1,250.50", "  Lunch   cafe ")
    assert clean["date"] == "2026-12-15"
    assert clean["type"] == "expense"
    assert clean["category"] == "Food"
    assert clean["amount"] == 1250.50
    assert clean["description"] == "Lunch cafe"

    with pytest.raises(ValueError, match="greater than zero"):
        validate_transaction_fields("2026-12-15", "expense", "Food", -500, "Bad")

    with pytest.raises(ValueError, match="greater than zero"):
        validate_transaction_fields("2026-12-15", "income", "Salary", 0, "Zero")

    with pytest.raises(ValueError, match="Invalid expense category"):
        validate_transaction_fields("2026-12-15", "expense", "Crypto", 100, "Invalid")


# ---------------------------------------------------------------------------
# 7. CSV Validation & Duplicate Detection
# ---------------------------------------------------------------------------
def test_csv_validation_missing_columns_and_invalid_rows():
    missing_df = pd.DataFrame([{"date": "2026-12-01", "type": "expense", "category": "Food", "description": "Missing amt"}])
    res_missing = validate_csv_dataframe(missing_df)
    assert "amount" in res_missing["missing_columns"]
    assert res_missing["valid_rows"] == []

    mixed_df = pd.DataFrame(
        [
            {"date": "2026-12-01", "type": "income", "category": "Salary", "amount": "50000", "description": "Salary"},
            {"date": "2026-12-01", "type": "income", "category": "Salary", "amount": "50000", "description": "Salary"},
            {"date": "not-a-date", "type": "expense", "category": "Food", "amount": "500", "description": "Bad date"},
            {"date": "2026-12-02", "type": "expense", "category": "Food", "amount": "-100", "description": "Negative"},
            {"date": "2026-12-03", "type": "expense", "category": "UnknownCat", "amount": "200", "description": "Bad cat"},
        ]
    )
    res_mixed = validate_csv_dataframe(mixed_df)
    assert res_mixed["missing_columns"] == []
    assert len(res_mixed["valid_rows"]) == 1
    assert len(res_mixed["duplicate_rows"]) == 1
    assert len(res_mixed["invalid_rows"]) == 3


def test_sample_csv_file_is_valid():
    assert SAMPLE_CSV_PATH.exists(), "sample_transactions.csv must exist"
    df = parse_csv_bytes(SAMPLE_CSV_PATH.read_bytes())
    res = validate_csv_dataframe(df)
    assert res["missing_columns"] == []
    assert len(res["invalid_rows"]) == 0
    assert len(res["duplicate_rows"]) == 0
    assert len(res["valid_rows"]) >= 50


# ---------------------------------------------------------------------------
# 8. AI Advisor Rule-Based Insights & Ollama Fallback
# ---------------------------------------------------------------------------
def test_ai_rule_based_insights_cite_exact_numbers():
    tx_df = _make_tx_df(
        [
            {"date": "2026-12-01", "type": "income", "category": "Salary", "amount": 50000, "description": "Secret Employer Name"},
            {"date": "2026-12-02", "type": "expense", "category": "Rent", "amount": 20000},
            {"date": "2026-12-05", "type": "expense", "category": "Food", "amount": 6200},
            {"date": "2026-12-08", "type": "expense", "category": "Shopping", "amount": 15800},
        ]
    )
    budgets_df = pd.DataFrame([{"month": "2026-12", "category": "Food", "budget_limit": 5000.0}])
    goals_df = pd.DataFrame(
        [{"title": "Buy Laptop", "target_amount": 60000.0, "saved_amount": 25000.0, "target_date": "2027-12-01"}]
    )

    analysis = generate_rule_based_insights(tx_df, budgets_df, goals_df, "2026-12")
    all_text = " ".join(i["recommendation"] + " " + i["trigger"] for i in analysis["insights"])

    assert "84.0%" in all_text  # 42000 / 50000
    assert "Food budget exceeded" in " ".join(i["title"] for i in analysis["insights"])
    assert "Rs. 1,200.00" in all_text
    assert "124.0%" in all_text
    assert "educational purposes only" in analysis["disclaimer"].lower()

    # Verify raw transaction descriptions are NOT sent to Ollama prompt
    _, user_prompt = _build_safe_ollama_prompt(analysis)
    assert "Secret Employer Name" not in user_prompt


def test_ollama_unavailable_falls_back_gracefully():
    tx_df = _make_tx_df(
        [
            {"date": "2026-12-01", "type": "income", "category": "Salary", "amount": 50000},
            {"date": "2026-12-02", "type": "expense", "category": "Food", "amount": 12000},
        ]
    )
    analysis = generate_rule_based_insights(tx_df, pd.DataFrame(), pd.DataFrame(), "2026-12")

    with patch("ai_advisor.check_ollama_status") as mock_status:
        mock_status.return_value = {
            "available": False,
            "url": "http://localhost:11434",
            "models": [],
            "error": "Ollama server not reachable.",
        }
        result = generate_ollama_explanation(analysis, model="llama3.2:latest")
        assert result["success"] is False
        assert result["mode"] == "rule_based_fallback"
        assert "rule-based insights" in result["message"].lower()

    with patch("ai_advisor.check_ollama_status") as mock_status:
        mock_status.return_value = {
            "available": True,
            "url": "http://localhost:11434",
            "models": ["mistral:latest"],
            "error": "",
        }
        result = generate_ollama_explanation(analysis, model="nonexistent-model")
        assert result["success"] is False
        assert result["mode"] == "rule_based_fallback"
        assert "not installed" in result["message"].lower()


def test_chatbot_answers_and_guardrails():
    tx_df = _make_tx_df(
        [
            {"date": "2026-11-01", "type": "income", "category": "Salary", "amount": 50000},
            {"date": "2026-11-05", "type": "expense", "category": "Food", "amount": 4000},
            {"date": "2026-12-01", "type": "income", "category": "Salary", "amount": 50000},
            {"date": "2026-12-05", "type": "expense", "category": "Food", "amount": 6200},
            {"date": "2026-12-08", "type": "expense", "category": "Rent", "amount": 15000},
        ]
    )
    budgets_df = pd.DataFrame([{"month": "2026-12", "category": "Food", "budget_limit": 5000.0}])
    goals_df = pd.DataFrame(
        [{"title": "Buy Laptop", "target_amount": 60000.0, "saved_amount": 25000.0, "target_date": "2027-12-01"}]
    )

    # Budget overrun query
    r_bud = answer_finance_question("Am I over budget anywhere?", tx_df, budgets_df, goals_df, "2026-12")
    assert "Food" in r_bud["reply"]
    assert "124.0%" in r_bud["reply"]
    assert "Rs. 1,200.00" in r_bud["reply"]

    # Specific category query
    r_cat = answer_finance_question("How much did I spend on Food?", tx_df, budgets_df, goals_df, "2026-12")
    assert "Rs. 6,200.00" in r_cat["reply"]

    # Savings goal query
    r_goal = answer_finance_question("How are my savings goals doing?", tx_df, budgets_df, goals_df, "2026-12")
    assert "Buy Laptop" in r_goal["reply"]
    assert "Rs. 25,000.00" in r_goal["reply"]

    # Policy guardrail blocks stock/investment advice
    r_stock = answer_finance_question("Which stock or mutual fund should I buy?", tx_df, budgets_df, goals_df, "2026-12")
    assert r_stock["source"] == "policy_guardrail"
    assert "cannot provide investment" in r_stock["reply"].lower()

    # Ollama chat fallback returns deterministic reply when offline
    with patch("ai_advisor.check_ollama_status") as mock_status:
        mock_status.return_value = {"available": False, "url": "http://localhost:11434", "models": [], "error": "Offline"}
        fb = generate_ollama_chat_reply("Am I over budget?", r_bud)
        assert fb["mode"] == "rule_based_fallback"
        assert "124.0%" in fb["reply"]
