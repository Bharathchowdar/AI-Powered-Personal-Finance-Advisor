"""Rule-based financial recommendation engine with optional local Ollama explanations.

Design guarantee:
- Python calculates all financial numbers deterministically first.
- Rule-based insights always work with zero external dependencies or API keys.
- Ollama (when installed, running, and opted in) ONLY receives aggregated numeric
  summaries (never raw descriptions or credentials) to write plain-English explanations.
- Numbers are never invented or replaced by the LLM.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from datetime import date
from typing import Any

import pandas as pd

from finance_engine import (
    calculate_budget_status,
    calculate_category_breakdown,
    calculate_monthly_trends,
    calculate_overall_savings_summary,
    calculate_savings_goal_progress,
    calculate_summary,
    filter_df_by_month,
)
from utils import (
    DISCRETIONARY_CATEGORIES,
    EDUCATIONAL_DISCLAIMER,
    format_inr,
    month_label,
    previous_month_key,
)

DEFAULT_OLLAMA_URL = "http://localhost:11434"
DEFAULT_OLLAMA_MODEL = "llama3.2:latest"


# ---------------------------------------------------------------------------
# Deterministic Rule-Based Engine
# ---------------------------------------------------------------------------
def build_financial_snapshot(
    transactions_df: pd.DataFrame,
    budgets_df: pd.DataFrame,
    goals_df: pd.DataFrame,
    month_key: str,
) -> dict[str, Any]:
    """Build a complete, verified numeric summary for a selected month."""
    month_tx = filter_df_by_month(transactions_df, month_key)
    prev_month = previous_month_key(month_key)
    prev_tx = filter_df_by_month(transactions_df, prev_month)

    summary = calculate_summary(month_tx)
    prev_summary = calculate_summary(prev_tx)
    cat_breakdown = calculate_category_breakdown(month_tx, tx_type="expense")
    budget_status = calculate_budget_status(transactions_df, budgets_df, month_key)
    savings_summary = calculate_overall_savings_summary(goals_df)

    discretionary_total = 0.0
    if not cat_breakdown.empty:
        disc_rows = cat_breakdown.loc[cat_breakdown["category"].isin(DISCRETIONARY_CATEGORIES)]
        discretionary_total = round(float(disc_rows["amount"].sum()), 2)

    subscriptions_total = 0.0
    subscriptions_count = 0
    if not month_tx.empty:
        sub_rows = month_tx.loc[
            (month_tx["type"] == "expense") & (month_tx["category"] == "Subscriptions")
        ]
        if not sub_rows.empty:
            subscriptions_total = round(float(sub_rows["amount"].sum()), 2)
            subscriptions_count = int(len(sub_rows))

    # Month-over-month expense change
    mom_change_amt: float | None = None
    mom_change_pct: float | None = None
    if prev_summary["total_expenses"] > 0 and summary["total_expenses"] > 0:
        mom_change_amt = round(summary["total_expenses"] - prev_summary["total_expenses"], 2)
        mom_change_pct = round(
            (mom_change_amt / prev_summary["total_expenses"]) * 100.0, 1
        )

    trends_df = calculate_monthly_trends(transactions_df)

    return {
        "month": month_key,
        "month_label": month_label(month_key),
        "summary": summary,
        "previous_month": prev_month,
        "previous_month_label": month_label(prev_month),
        "previous_summary": prev_summary,
        "mom_expense_change": mom_change_amt,
        "mom_expense_change_pct": mom_change_pct,
        "category_breakdown": cat_breakdown,
        "budget_status": budget_status,
        "savings_summary": savings_summary,
        "goals_df": goals_df,
        "discretionary_total": discretionary_total,
        "subscriptions_total": subscriptions_total,
        "subscriptions_count": subscriptions_count,
        "monthly_trends": trends_df,
    }


def generate_rule_based_insights(
    transactions_df: pd.DataFrame,
    budgets_df: pd.DataFrame,
    goals_df: pd.DataFrame,
    month_key: str,
) -> dict[str, Any]:
    """Generate transparent, deterministic, educational financial insights."""
    snapshot = build_financial_snapshot(transactions_df, budgets_df, goals_df, month_key)
    s = snapshot["summary"]
    cat_df = snapshot["category_breakdown"]
    budget_df = snapshot["budget_status"]
    goals = snapshot["goals_df"]
    insights: list[dict[str, Any]] = []

    m_lbl = snapshot["month_label"]
    total_inc = s["total_income"]
    total_exp = s["total_expenses"]
    net_bal = s["net_balance"]
    exp_ratio = s["expense_ratio"]
    surplus_rate = s["surplus_rate"]

    if s["total_transactions"] == 0:
        insights.append(
            {
                "title": f"No records found for {m_lbl}",
                "severity": "info",
                "category": "Getting Started",
                "trigger": f"0 transactions recorded in {m_lbl}",
                "recommendation": (
                    f"Add income and expense transactions for {m_lbl}, or import a CSV file, "
                    "to unlock personalized spending ratios, budget alerts, and trend insights."
                ),
            }
        )
        return {
            "snapshot": snapshot,
            "insights": insights,
            "disclaimer": EDUCATIONAL_DISCLAIMER,
            "engine": "rule_based",
        }

    # 1. Income vs Expense ratio & balance checks
    if total_inc == 0 and total_exp > 0:
        insights.append(
            {
                "title": "Expenses recorded without monthly income",
                "severity": "warning",
                "category": "Income Tracking",
                "trigger": f"Income = {format_inr(0)} | Expenses = {format_inr(total_exp)}",
                "recommendation": (
                    f"You recorded {format_inr(total_exp)} in expenses for {m_lbl} with no "
                    "income entries yet. Add your income records so your surplus rate and "
                    "expense ratio can be calculated accurately."
                ),
            }
        )
    elif total_exp > total_inc and total_inc > 0:
        deficit = total_exp - total_inc
        insights.append(
            {
                "title": "Monthly spending exceeded income",
                "severity": "critical",
                "category": "Cash Flow",
                "trigger": (
                    f"Expenses ({format_inr(total_exp)}) > Income ({format_inr(total_inc)}) | "
                    f"Ratio = {exp_ratio:.1f}%"
                ),
                "recommendation": (
                    f"Your expenses represent {exp_ratio:.1f}% of your income in {m_lbl}, "
                    f"leaving a negative net balance of {format_inr(-deficit)}. Review non-essential "
                    "categories first to identify where monthly spending can be trimmed."
                ),
            }
        )
    elif exp_ratio is not None and exp_ratio >= 80.0:
        insights.append(
            {
                "title": "High expense-to-income ratio",
                "severity": "warning",
                "category": "Cash Flow",
                "trigger": (
                    f"Expenses = {format_inr(total_exp)} / Income = {format_inr(total_inc)} "
                    f"({exp_ratio:.1f}%)"
                ),
                "recommendation": (
                    f"Your expenses represent {exp_ratio:.1f}% of your income "
                    f"({format_inr(total_exp)} of {format_inr(total_inc)}), leaving an estimated "
                    f"surplus of {format_inr(net_bal)} ({surplus_rate:.1f}%). Consider reviewing "
                    "your discretionary expenses to improve your monthly savings potential."
                ),
            }
        )
    elif exp_ratio is not None and exp_ratio <= 60.0 and total_inc > 0:
        insights.append(
            {
                "title": "Healthy estimated surplus buffer",
                "severity": "positive",
                "category": "Cash Flow",
                "trigger": (
                    f"Expenses = {exp_ratio:.1f}% of income | Estimated surplus = {surplus_rate:.1f}%"
                ),
                "recommendation": (
                    f"Your expenses used {exp_ratio:.1f}% of your recorded income ({format_inr(total_exp)} "
                    f"of {format_inr(total_inc)}), leaving an estimated surplus of {format_inr(net_bal)}. "
                    "If this reflects actual unspent cash, consider explicitly transferring a portion "
                    "toward one of your savings goals."
                ),
            }
        )
    elif exp_ratio is not None:
        insights.append(
            {
                "title": "Moderate spending pace",
                "severity": "info",
                "category": "Cash Flow",
                "trigger": (
                    f"Expenses = {format_inr(total_exp)} ({exp_ratio:.1f}% of income)"
                ),
                "recommendation": (
                    f"Your expenses represent {exp_ratio:.1f}% of your income in {m_lbl}, with an "
                    f"estimated surplus of {format_inr(net_bal)} ({surplus_rate:.1f}%). Setting "
                    "category limits for flexible spending can help protect this buffer."
                ),
            }
        )

    # 2. Exceeded & Near-limit budgets
    if not budget_df.empty:
        exceeded = budget_df.loc[budget_df["status"] == "Exceeded"].sort_values(
            "overspent", ascending=False
        )
        for _, row in exceeded.iterrows():
            cat = str(row["category"])
            actual = float(row["actual_spending"])
            limit = float(row["budget_limit"])
            over = float(row["overspent"])
            util = float(row["utilization_pct"])
            insights.append(
                {
                    "title": f"{cat} budget exceeded",
                    "severity": "critical",
                    "category": cat,
                    "trigger": (
                        f"{cat} spending ({format_inr(actual)}) exceeded budget "
                        f"({format_inr(limit)}) — {util:.1f}% used"
                    ),
                    "recommendation": (
                        f"{cat} spending exceeded the monthly {cat} budget by {format_inr(over)} "
                        f"({util:.1f}% utilization). Review avoidable {cat.lower()} expenses and "
                        "check whether your monthly limit needs adjustment."
                    ),
                }
            )

        near = budget_df.loc[budget_df["status"] == "Near Limit"].sort_values(
            "utilization_pct", ascending=False
        )
        for _, row in near.iterrows():
            cat = str(row["category"])
            actual = float(row["actual_spending"])
            limit = float(row["budget_limit"])
            rem = float(row["remaining"])
            util = float(row["utilization_pct"])
            insights.append(
                {
                    "title": f"{cat} budget nearing its limit",
                    "severity": "warning",
                    "category": cat,
                    "trigger": f"{cat} utilization reached {util:.1f}% ({format_inr(actual)} / {format_inr(limit)})",
                    "recommendation": (
                        f"You have used {util:.1f}% of your {cat} budget for {m_lbl}, with "
                        f"{format_inr(rem)} remaining. Keep an eye on upcoming {cat.lower()} "
                        "purchases to finish the month within your limit."
                    ),
                }
            )

    # 3. Highest spending category
    if not cat_df.empty and total_exp > 0:
        top = cat_df.iloc[0]
        top_cat = str(top["category"])
        top_amt = float(top["amount"])
        top_share = float(top["share_pct"])
        if top_share >= 30.0:
            insights.append(
                {
                    "title": f"Top spending category: {top_cat}",
                    "severity": "info",
                    "category": top_cat,
                    "trigger": (
                        f"{top_cat} = {format_inr(top_amt)} ({top_share:.1f}% of total expenses)"
                    ),
                    "recommendation": (
                        f"{top_cat} is your largest expense category in {m_lbl} at {format_inr(top_amt)}, "
                        f"accounting for {top_share:.1f}% of your {format_inr(total_exp)} total spending. "
                        "Focusing small reductions on your top category typically has the biggest impact."
                    ),
                }
            )

    # 4. Discretionary spending cluster
    disc_total = snapshot["discretionary_total"]
    if total_exp > 0 and disc_total > 0:
        disc_share = round((disc_total / total_exp) * 100.0, 1)
        if disc_share >= 35.0:
            insights.append(
                {
                    "title": "Flexible & discretionary spending share is notable",
                    "severity": "warning" if disc_share >= 50.0 else "info",
                    "category": "Discretionary",
                    "trigger": (
                        f"Food + Shopping + Entertainment + Subscriptions = {format_inr(disc_total)} "
                        f"({disc_share:.1f}% of expenses)"
                    ),
                    "recommendation": (
                        f"Flexible categories totaled {format_inr(disc_total)} ({disc_share:.1f}% of "
                        f"monthly expenses in {m_lbl}). Reviewing impulse shopping, dining out, and "
                        "unused entertainment expenses is a practical place to look for savings."
                    ),
                }
            )

    # 5. Recurring subscriptions check
    if snapshot["subscriptions_total"] > 0:
        sub_amt = snapshot["subscriptions_total"]
        sub_cnt = snapshot["subscriptions_count"]
        sub_share = round((sub_amt / total_exp) * 100.0, 1) if total_exp > 0 else 0.0
        insights.append(
            {
                "title": "Review recurring subscriptions",
                "severity": "info",
                "category": "Subscriptions",
                "trigger": f"{sub_cnt} subscription transaction(s) totaling {format_inr(sub_amt)}",
                "recommendation": (
                    f"You recorded {sub_cnt} subscription payment(s) totaling {format_inr(sub_amt)} "
                    f"({sub_share:.1f}% of {m_lbl} expenses). Audit active memberships periodically "
                    "to pause or cancel services you no longer use regularly."
                ),
            }
        )

    # 6. Month-over-month spending trend
    mom_amt = snapshot["mom_expense_change"]
    mom_pct = snapshot["mom_expense_change_pct"]
    if mom_amt is not None and mom_pct is not None:
        prev_lbl = snapshot["previous_month_label"]
        if mom_pct >= 15.0:
            insights.append(
                {
                    "title": "Spending rose compared to last month",
                    "severity": "warning",
                    "category": "Trend",
                    "trigger": f"{m_lbl} vs {prev_lbl}: +{format_inr(mom_amt)} (+{mom_pct:.1f}%)",
                    "recommendation": (
                        f"Your total expenses increased by {format_inr(mom_amt)} ({mom_pct:.1f}%) "
                        f"compared to {prev_lbl} ({format_inr(snapshot['previous_summary']['total_expenses'])}). "
                        "Compare category totals in Financial Analytics to see whether this was a "
                        "one-time expense or a recurring shift."
                    ),
                }
            )
        elif mom_pct <= -10.0:
            insights.append(
                {
                    "title": "Spending decreased compared to last month",
                    "severity": "positive",
                    "category": "Trend",
                    "trigger": f"{m_lbl} vs {prev_lbl}: {format_inr(mom_amt)} ({mom_pct:.1f}%)",
                    "recommendation": (
                        f"Your total expenses dropped by {format_inr(abs(mom_amt))} ({abs(mom_pct):.1f}%) "
                        f"compared to {prev_lbl} ({format_inr(snapshot['previous_summary']['total_expenses'])}). "
                        "Keeping track of what worked can help you sustain this lower spending level."
                    ),
                }
            )

    # 7. Unbudgeted spending categories
    if not budget_df.empty:
        unbudgeted_spend = budget_df.loc[
            (budget_df["budget_limit"] == 0) & (budget_df["actual_spending"] > 0)
        ]
        if len(unbudgeted_spend) > 0:
            cats = ", ".join(unbudgeted_spend["category"].head(4).tolist())
            extra = (
                f" and {len(unbudgeted_spend) - 4} more"
                if len(unbudgeted_spend) > 4
                else ""
            )
            unb_total = float(unbudgeted_spend["actual_spending"].sum())
            insights.append(
                {
                    "title": "Some spending categories have no budget set",
                    "severity": "info",
                    "category": "Budget Coverage",
                    "trigger": f"{len(unbudgeted_spend)} active category(ies) totaling {format_inr(unb_total)} have no limit",
                    "recommendation": (
                        f"Spending was recorded in {cats}{extra} ({format_inr(unb_total)} total) "
                        f"without a monthly budget limit for {m_lbl}. Adding limits gives you "
                        "proactive early warnings."
                    ),
                }
            )

    # 8. Savings goal check (explicitly recorded savings only)
    if not goals.empty:
        for _, g in goals.iterrows():
            prog = calculate_savings_goal_progress(
                g["saved_amount"], g["target_amount"], str(g["target_date"])
            )
            title = str(g["title"])
            if prog["is_completed"]:
                insights.append(
                    {
                        "title": f"Savings goal reached: {title}",
                        "severity": "positive",
                        "category": "Savings Goals",
                        "trigger": (
                            f"Recorded {format_inr(g['saved_amount'])} / Target {format_inr(g['target_amount'])} "
                            f"({prog['progress_pct']:.1f}%)"
                        ),
                        "recommendation": (
                            f"Your recorded savings for '{title}' have reached the target of "
                            f"{format_inr(g['target_amount'])}. Well done on tracking your contributions!"
                        ),
                    }
                )
            elif prog["suggested_monthly_save"] is not None:
                req = prog["suggested_monthly_save"]
                months_left = prog["months_left"]
                insights.append(
                    {
                        "title": f"Savings goal pace: {title}",
                        "severity": "info",
                        "category": "Savings Goals",
                        "trigger": (
                            f"{prog['progress_pct']:.1f}% funded | Remaining {format_inr(prog['remaining'])} "
                            f"| {months_left} month(s) left"
                        ),
                        "recommendation": (
                            f"To reach '{title}' ({format_inr(g['target_amount'])}) by {g['target_date']}, "
                            f"you still need {format_inr(prog['remaining'])} — roughly "
                            f"{format_inr(req)} per month based on your remaining timeline."
                        ),
                    }
                )
            elif prog["months_left"] == 0 and not prog["is_completed"]:
                insights.append(
                    {
                        "title": f"Savings goal past target date: {title}",
                        "severity": "warning",
                        "category": "Savings Goals",
                        "trigger": (
                            f"Target date {g['target_date']} | Remaining {format_inr(prog['remaining'])}"
                        ),
                        "recommendation": (
                            f"Your goal '{title}' still needs {format_inr(prog['remaining'])} past its "
                            "target date. Consider revising the target date or recording additional "
                            "contributions when funds are available."
                        ),
                    }
                )

    return {
        "snapshot": snapshot,
        "insights": insights,
        "disclaimer": EDUCATIONAL_DISCLAIMER,
        "engine": "rule_based",
    }


# ---------------------------------------------------------------------------
# Optional Local Ollama Integration
# ---------------------------------------------------------------------------
def _normalize_ollama_url(base_url: str) -> str:
    url = (base_url or DEFAULT_OLLAMA_URL).strip().rstrip("/")
    if not url.startswith(("http://", "https://")):
        url = "http://" + url
    return url


def check_ollama_status(
    base_url: str = DEFAULT_OLLAMA_URL,
    timeout: float = 2.5,
) -> dict[str, Any]:
    """Check if local Ollama is reachable and list installed model names."""
    url = _normalize_ollama_url(base_url) + "/api/tags"
    req = urllib.request.Request(url, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        models = [m.get("name", "") for m in data.get("models", []) if m.get("name")]
        return {
            "available": True,
            "url": _normalize_ollama_url(base_url),
            "models": models,
            "error": "",
        }
    except urllib.error.URLError as exc:
        return {
            "available": False,
            "url": _normalize_ollama_url(base_url),
            "models": [],
            "error": f"Ollama server not reachable at {url} ({exc.reason}).",
        }
    except Exception as exc:
        return {
            "available": False,
            "url": _normalize_ollama_url(base_url),
            "models": [],
            "error": f"Could not query Ollama: {exc}",
        }


def _build_safe_ollama_prompt(analysis: dict[str, Any]) -> tuple[str, str]:
    """Build system + user prompts using ONLY verified aggregated financial summaries.

    No raw transaction descriptions, account numbers, or credentials are sent.
    """
    snap = analysis["snapshot"]
    s = snap["summary"]
    cat_df = snap["category_breakdown"]
    budget_df = snap["budget_status"]

    top_cats = [
        {"category": str(r["category"]), "amount_inr": round(float(r["amount"]), 2), "share_pct": float(r["share_pct"])}
        for _, r in cat_df.head(5).iterrows()
    ] if not cat_df.empty else []

    exceeded_budgets = [
        {
            "category": str(r["category"]),
            "budget_inr": float(r["budget_limit"]),
            "spent_inr": float(r["actual_spending"]),
            "overspent_inr": float(r["overspent"]),
            "utilization_pct": float(r["utilization_pct"]),
        }
        for _, r in budget_df.loc[budget_df["status"] == "Exceeded"].iterrows()
    ] if not budget_df.empty else []

    verified_summary = {
        "month": snap["month_label"],
        "total_income_inr": s["total_income"],
        "total_expenses_inr": s["total_expenses"],
        "net_balance_inr": s["net_balance"],
        "estimated_surplus_rate_pct": s["surplus_rate"],
        "expense_to_income_ratio_pct": s["expense_ratio"],
        "top_expense_categories": top_cats,
        "exceeded_budgets": exceeded_budgets,
        "discretionary_spending_inr": snap["discretionary_total"],
        "savings_goals_summary": {
            "goal_count": snap["savings_summary"]["goal_count"],
            "total_recorded_saved_inr": snap["savings_summary"]["total_saved"],
            "total_target_inr": snap["savings_summary"]["total_target"],
            "overall_progress_pct": snap["savings_summary"]["overall_progress_pct"],
        },
        "rule_based_findings": [
            {"title": i["title"], "trigger": i["trigger"]} for i in analysis["insights"][:8]
        ],
    }

    system_prompt = (
        "You are an educational personal finance assistant inside FinWise AI. "
        "Explain the user's monthly financial summary in simple, supportive English. "
        "STRICT RULES:\n"
        "1. Use ONLY the exact numbers provided in the JSON summary. Do NOT invent, estimate, or calculate new currency amounts.\n"
        "2. Use 'Rs.' for INR values.\n"
        "3. Do NOT provide investment advice, stock/mutual fund tips, guaranteed returns, or tax advice.\n"
        "4. Remind the user that net balance is an estimated surplus, not necessarily actual cash saved.\n"
        "5. Structure your reply cleanly with: Overview, Key Patterns, Practical Budgeting Steps (3-4 bullet points), and Educational Note.\n"
        "6. Keep the explanation concise (under 220 words)."
    )

    user_prompt = (
        "Here is the verified monthly summary computed by Python (reference these numbers verbatim):\n"
        + json.dumps(verified_summary, indent=2)
    )
    return system_prompt, user_prompt


def _extract_numeric_tokens(text: str) -> set[str]:
    """Extract formatted decimal/integer numbers for hallucination sanity checking."""
    tokens = re.findall(r"\b\d[\d,]*(?:\.\d+)?\b", text or "")
    normalized = set()
    for t in tokens:
        clean = t.replace(",", "")
        try:
            normalized.add(f"{float(clean):.2f}")
        except ValueError:
            continue
    return normalized


def generate_ollama_explanation(
    analysis: dict[str, Any],
    model: str = DEFAULT_OLLAMA_MODEL,
    base_url: str = DEFAULT_OLLAMA_URL,
    timeout: float = 45.0,
) -> dict[str, Any]:
    """Request a natural-language explanation from local Ollama, falling back gracefully."""
    status = check_ollama_status(base_url=base_url)
    if not status["available"]:
        return {
            "success": False,
            "mode": "rule_based_fallback",
            "model": model,
            "text": "",
            "message": f"{status['error']} Showing deterministic rule-based insights instead.",
            "unverified_numbers": [],
        }

    available_models = status["models"]
    target_model = model.strip()
    if available_models and target_model not in available_models:
        # Allow prefix match (e.g., 'llama3.2' matching 'llama3.2:latest')
        matched = next(
            (m for m in available_models if m == target_model or m.startswith(target_model + ":")),
            None,
        )
        if not matched:
            return {
                "success": False,
                "mode": "rule_based_fallback",
                "model": target_model,
                "text": "",
                "message": (
                    f"Model '{target_model}' is not installed in Ollama. "
                    f"Available models: {', '.join(available_models)}. "
                    f"Run `ollama pull {target_model}` or pick an installed model. "
                    "Showing rule-based insights instead."
                ),
                "unverified_numbers": [],
            }
        target_model = matched
    elif not available_models:
        return {
            "success": False,
            "mode": "rule_based_fallback",
            "model": target_model,
            "text": "",
            "message": (
                f"Ollama is running, but no models are installed yet. "
                f"Run `ollama pull {target_model}` in PowerShell. Showing rule-based insights instead."
            ),
            "unverified_numbers": [],
        }

    system_prompt, user_prompt = _build_safe_ollama_prompt(analysis)
    payload = {
        "model": target_model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "stream": False,
        "options": {"temperature": 0.2},
    }

    url = _normalize_ollama_url(base_url) + "/api/chat"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        text = (body.get("message", {}) or {}).get("content", "").strip()
        if not text:
            return {
                "success": False,
                "mode": "rule_based_fallback",
                "model": target_model,
                "text": "",
                "message": "Ollama returned an empty response. Showing rule-based insights instead.",
                "unverified_numbers": [],
            }

        # Sanity check: flag numeric values >= 100 that weren't present in the source prompt
        source_nums = _extract_numeric_tokens(user_prompt)
        output_nums = _extract_numeric_tokens(text)
        unverified = sorted(
            n for n in (output_nums - source_nums) if float(n) >= 100.0 and float(n) != float(date.today().year)
        )

        return {
            "success": True,
            "mode": "ollama",
            "model": target_model,
            "text": text,
            "message": f"Generated locally with Ollama ({target_model}) from verified Python calculations.",
            "unverified_numbers": unverified,
        }
    except urllib.error.HTTPError as exc:
        return {
            "success": False,
            "mode": "rule_based_fallback",
            "model": target_model,
            "text": "",
            "message": f"Ollama returned HTTP {exc.code}. Showing rule-based insights instead.",
            "unverified_numbers": [],
        }
    except Exception as exc:
        return {
            "success": False,
            "mode": "rule_based_fallback",
            "model": target_model,
            "text": "",
            "message": f"Ollama generation failed ({type(exc).__name__}: {exc}). Showing rule-based insights instead.",
            "unverified_numbers": [],
        }


# ---------------------------------------------------------------------------
# Interactive Financial Advisor Chatbot Engine (Deterministic + Optional Ollama)
# ---------------------------------------------------------------------------
_ADVICE_REFUSAL_TERMS: tuple[str, ...] = (
    "stock",
    "stocks",
    "mutual fund",
    "crypto",
    "bitcoin",
    "guaranteed return",
    "tax filing",
    "tax return",
    "which share",
    "buy nifty",
    "etf",
)


def answer_finance_question(
    question: str,
    transactions_df: pd.DataFrame,
    budgets_df: pd.DataFrame,
    goals_df: pd.DataFrame,
    month_key: str,
) -> dict[str, Any]:
    """Answer a user's natural-language finance question using verified local calculations.

    Always deterministic and offline-ready. Never invents financial figures.
    """
    from utils import EXPENSE_CATEGORIES, INCOME_SOURCES, format_pct

    q = (question or "").strip()
    ql = q.lower()
    analysis = generate_rule_based_insights(transactions_df, budgets_df, goals_df, month_key)
    snap = analysis["snapshot"]
    s = snap["summary"]
    m_lbl = snap["month_label"]
    cat_df = snap["category_breakdown"]
    budget_df = snap["budget_status"]
    goals = snap["goals_df"]
    trends_df = snap["monthly_trends"]

    # Educational safety boundary
    if any(term in ql for term in _ADVICE_REFUSAL_TERMS):
        return {
            "reply": (
                "I cannot provide investment recommendations, stock or mutual fund picks, "
                "guaranteed returns, or personalized tax advice. "
                "However, I can help you review your **recorded income, expenses, budgets, "
                "discretionary spending, trends, and savings goals** for "
                f"**{m_lbl}**.\n\n"
                "*Financial insights are for educational purposes only.*"
            ),
            "source": "policy_guardrail",
            "analysis": analysis,
        }

    # Greetings / help
    if ql in ("hi", "hello", "hey", "help", "what can you do", "what can you do?") or ql.startswith("hi "):
        return {
            "reply": (
                f"Hello! I am your **FinWise AI** assistant for **{m_lbl}**.\n\n"
                "You can ask me questions like:\n"
                "- *\"Give me my monthly summary\"*\n"
                "- *\"How much did I spend on Food?\"*\n"
                "- *\"Am I over budget anywhere?\"*\n"
                "- *\"What is my highest spending category?\"*\n"
                "- *\"How are my savings goals doing?\"*\n"
                "- *\"Compare this month to last month\"*\n"
                "- *\"How can I save more money?\"*\n\n"
                "Every number I share comes directly from your local SQLite records."
            ),
            "source": "deterministic_chat",
            "analysis": analysis,
        }

    if s["total_transactions"] == 0 and not any(k in ql for k in ("goal", "saving goal", "target")):
        return {
            "reply": (
                f"I don't see any transactions recorded for **{m_lbl}** yet. "
                "Add income or expense entries (or import a CSV via **CSV & Data Management**) "
                "and ask me again — I'll analyze your exact numbers right away."
            ),
            "source": "deterministic_chat",
            "analysis": analysis,
        }

    # 1. Specific expense category lookup
    matched_exp_cat = next((c for c in EXPENSE_CATEGORIES if c.lower() in ql), None)
    if matched_exp_cat and not any(k in ql for k in ("budget", "over budget", "limit")):
        amt = 0.0
        share = 0.0
        cnt = 0
        if not cat_df.empty:
            hit = cat_df.loc[cat_df["category"] == matched_exp_cat]
            if not hit.empty:
                amt = float(hit.iloc[0]["amount"])
                share = float(hit.iloc[0]["share_pct"])
                cnt = int(hit.iloc[0]["count"])
        b_note = ""
        if not budget_df.empty:
            brow = budget_df.loc[budget_df["category"] == matched_exp_cat].iloc[0]
            if float(brow["budget_limit"]) > 0:
                b_note = (
                    f"\n- **Budget:** {format_inr(brow['budget_limit'])} "
                    f"({format_pct(brow['utilization_pct'])} used — status: **{brow['status']}**)"
                )
                if float(brow["overspent"]) > 0:
                    b_note += f", exceeded by **{format_inr(brow['overspent'])}**"
            else:
                b_note = "\n- **Budget:** Not set for this category"

        return {
            "reply": (
                f"Here is your **{matched_exp_cat}** spending for **{m_lbl}**:\n"
                f"- **Total Spent:** {format_inr(amt)} across **{cnt}** transaction(s)\n"
                f"- **Share of Monthly Expenses:** {share:.1f}%"
                f"{b_note}"
            ),
            "source": "deterministic_chat",
            "analysis": analysis,
        }

    # 2. Specific income source lookup
    matched_inc_src = next((src for src in INCOME_SOURCES if src.lower() in ql), None)
    if matched_inc_src:
        month_tx = transactions_df.loc[
            (transactions_df["date"].astype(str).str.startswith(month_key))
            & (transactions_df["type"] == "income")
            & (transactions_df["category"] == matched_inc_src)
        ] if not transactions_df.empty else pd.DataFrame()
        amt = round(float(month_tx["amount"].sum()), 2) if not month_tx.empty else 0.0
        cnt = int(len(month_tx))
        return {
            "reply": (
                f"Your **{matched_inc_src}** income for **{m_lbl}** totals "
                f"**{format_inr(amt)}** across **{cnt}** record(s)."
            ),
            "source": "deterministic_chat",
            "analysis": analysis,
        }

    # 3. Budget status / overspending
    if any(k in ql for k in ("budget", "over budget", "overspend", "exceed", "limit")):
        configured = budget_df.loc[budget_df["budget_limit"] > 0] if not budget_df.empty else pd.DataFrame()
        if configured.empty:
            return {
                "reply": (
                    f"No monthly budgets are configured for **{m_lbl}** yet (utilization: **Not set**). "
                    "Visit the **Budgets** page to set category limits and I'll alert you on overruns."
                ),
                "source": "deterministic_chat",
                "analysis": analysis,
            }
        exceeded = configured.loc[configured["status"] == "Exceeded"]
        near = configured.loc[configured["status"] == "Near Limit"]
        lines = [f"### Budget Status — {m_lbl}"]
        if matched_exp_cat:
            row = budget_df.loc[budget_df["category"] == matched_exp_cat].iloc[0]
            if float(row["budget_limit"]) <= 0:
                lines.append(f"- **{matched_exp_cat}:** Budget is **Not set** (actual spending: {format_inr(row['actual_spending'])}).")
            else:
                lines.append(
                    f"- **{matched_exp_cat}:** Spent {format_inr(row['actual_spending'])} / "
                    f"{format_inr(row['budget_limit'])} (**{format_pct(row['utilization_pct'])}** — {row['status']})"
                )
                if float(row["overspent"]) > 0:
                    lines.append(f"- Overspending amount: **{format_inr(row['overspent'])}**")
        else:
            if not exceeded.empty:
                lines.append("**Exceeded budgets:**")
                for _, r in exceeded.iterrows():
                    lines.append(
                        f"- **{r['category']}:** {format_inr(r['actual_spending'])} / "
                        f"{format_inr(r['budget_limit'])} (**{r['utilization_pct']:.1f}%**, "
                        f"over by **{format_inr(r['overspent'])}**)"
                    )
            if not near.empty:
                lines.append("**Near limit (80%–100%):**")
                for _, r in near.iterrows():
                    lines.append(
                        f"- **{r['category']}:** {r['utilization_pct']:.1f}% used "
                        f"({format_inr(r['remaining'])} left)"
                    )
            if exceeded.empty and near.empty:
                lines.append("All configured budgets are currently **On Track** below 80% utilization!")
            total_b = float(configured["budget_limit"].sum())
            total_spent_b = float(configured["actual_spending"].sum())
            util = round((total_spent_b / total_b) * 100.0, 1) if total_b > 0 else None
            lines.append(
                f"\n**Overall:** {format_inr(total_spent_b)} spent of {format_inr(total_b)} budgeted "
                f"(**{format_pct(util)}**)."
            )
        return {"reply": "\n".join(lines), "source": "deterministic_chat", "analysis": analysis}

    # 4. Savings goals
    if any(k in ql for k in ("goal", "laptop", "target", "progress")) or ("saving" in ql and "tip" not in ql and "more" not in ql and "reduce" not in ql and "rate" not in ql):
        ss = snap["savings_summary"]
        if goals.empty:
            return {
                "reply": (
                    "You haven't created any savings goals yet. Remember: FinWise AI tracks "
                    "**explicitly recorded** savings contributions rather than assuming unspent income is saved. "
                    "Open **Savings Goals** to create your first target!"
                ),
                "source": "deterministic_chat",
                "analysis": analysis,
            }
        lines = [
            f"### Savings Goals Summary",
            f"- **Total Recorded Savings:** {format_inr(ss['total_saved'])} of {format_inr(ss['total_target'])} "
            f"(**{format_pct(ss['overall_progress_pct'])}** overall)",
            f"- **Remaining:** {format_inr(ss['total_remaining'])} across **{ss['goal_count']}** goal(s) "
            f"({ss['completed_count']} completed)\n",
        ]
        for _, g in goals.iterrows():
            p = calculate_savings_goal_progress(g["saved_amount"], g["target_amount"], str(g["target_date"]))
            pace = (
                f" — ~{format_inr(p['suggested_monthly_save'])}/month pace"
                if p["suggested_monthly_save"] is not None
                else (" — Completed!" if p["is_completed"] else "")
            )
            lines.append(
                f"- **{g['title']}:** {format_inr(g['saved_amount'])} / {format_inr(g['target_amount'])} "
                f"(**{format_pct(p['progress_pct'])}**, target {g['target_date']}){pace}"
            )
        return {"reply": "\n".join(lines), "source": "deterministic_chat", "analysis": analysis}

    # 5. Top / highest spending category or category breakdown
    if any(k in ql for k in ("top", "highest", "biggest", "most", "largest", "where did my money", "breakdown", "categories")):
        if cat_df.empty:
            return {
                "reply": f"There are no recorded expenses for **{m_lbl}** yet.",
                "source": "deterministic_chat",
                "analysis": analysis,
            }
        top = cat_df.iloc[0]
        lines = [
            f"Your highest expense category in **{m_lbl}** is **{top['category']}** "
            f"at **{format_inr(top['amount'])}** (**{top['share_pct']:.1f}%** of total spending).\n",
            "**Top Expense Categories:**",
        ]
        for _, r in cat_df.head(5).iterrows():
            lines.append(
                f"- **{r['category']}:** {format_inr(r['amount'])} ({r['share_pct']:.1f}%, {int(r['count'])} transaction(s))"
            )
        return {"reply": "\n".join(lines), "source": "deterministic_chat", "analysis": analysis}

    # 6. Subscriptions / discretionary
    if any(k in ql for k in ("subscription", "recurring", "discretionary", "flexible", "want")):
        sub_t = snap["subscriptions_total"]
        sub_c = snap["subscriptions_count"]
        disc = snap["discretionary_total"]
        disc_share = round((disc / s["total_expenses"]) * 100.0, 1) if s["total_expenses"] > 0 else 0.0
        return {
            "reply": (
                f"### Flexible & Recurring Spending — {m_lbl}\n"
                f"- **Subscriptions:** {format_inr(sub_t)} across **{sub_c}** transaction(s)\n"
                f"- **Total Discretionary (Food, Shopping, Entertainment, Subscriptions):** "
                f"**{format_inr(disc)}** (**{disc_share:.1f}%** of monthly expenses)\n\n"
                "Reviewing unused memberships and impulse purchases is often the quickest way to free up surplus cash."
            ),
            "source": "deterministic_chat",
            "analysis": analysis,
        }

    # 7. Trends / month-over-month comparison
    if any(k in ql for k in ("compare", "last month", "previous", "trend", "change", "increase", "decrease", "mom")):
        mom_amt = snap["mom_expense_change"]
        mom_pct = snap["mom_expense_change_pct"]
        prev_lbl = snap["previous_month_label"]
        if mom_amt is None or mom_pct is None:
            return {
                "reply": (
                    f"I need expense records in both **{m_lbl}** and **{prev_lbl}** to calculate "
                    "a month-over-month comparison. Currently, "
                    f"**{m_lbl}** expenses total **{format_inr(s['total_expenses'])}**."
                ),
                "source": "deterministic_chat",
                "analysis": analysis,
            }
        direction = "increased" if mom_amt > 0 else ("decreased" if mom_amt < 0 else "stayed flat")
        lines = [
            f"### Month-over-Month Comparison ({m_lbl} vs {prev_lbl})",
            f"- **{prev_lbl} Expenses:** {format_inr(snap['previous_summary']['total_expenses'])}",
            f"- **{m_lbl} Expenses:** {format_inr(s['total_expenses'])}",
            f"- **Change:** Spending {direction} by **{format_inr(abs(mom_amt))}** (**{mom_pct:+.1f}%**)",
        ]
        if not trends_df.empty and len(trends_df) >= 2:
            avg_exp = round(float(trends_df["expenses"].mean()), 2)
            lines.append(f"- **All-time Monthly Average Expenses:** {format_inr(avg_exp)}")
        return {"reply": "\n".join(lines), "source": "deterministic_chat", "analysis": analysis}

    # 8. Practical saving tips / recommendations
    if any(k in ql for k in ("save", "tip", "advice", "suggest", "reduce", "cut", "improve", "insight", "recommend")):
        recs = [i for i in analysis["insights"] if i["severity"] in ("critical", "warning", "info")][:4]
        lines = [f"### Educational Suggestions — {m_lbl}"]
        for ins in recs:
            lines.append(f"- **{ins['title']}:** {ins['recommendation']}")
        if not recs:
            lines.append("- Your spending ratios and configured budgets look healthy this month!")
        lines.append("\n*Financial insights are for educational purposes only.*")
        return {"reply": "\n".join(lines), "source": "deterministic_chat", "analysis": analysis}

    # 9. Income / Expense / Balance / Surplus summary queries
    if any(k in ql for k in ("income", "earn", "salary", "expense", "spend", "spent", "balance", "surplus", "rate", "summary", "overview", "status")):
        lines = [
            f"### Financial Summary — {m_lbl}",
            f"- **Total Income:** {format_inr(s['total_income'])} ({s['income_count']} entry/entries)",
            f"- **Total Expenses:** {format_inr(s['total_expenses'])} ({s['expense_count']} entry/entries)",
            f"- **Net Balance:** {format_inr(s['net_balance'])} *(not necessarily bank account balance)*",
            f"- **Estimated Surplus Rate:** {format_pct(s['surplus_rate'], not_set_label='N/A (No income)')}",
            f"- **Expense-to-Income Ratio:** {format_pct(s['expense_ratio'], not_set_label='N/A (No income)')}",
        ]
        if not cat_df.empty:
            top = cat_df.iloc[0]
            lines.append(f"- **Top Expense Category:** {top['category']} ({format_inr(top['amount'])}, {top['share_pct']:.1f}%)")
        return {"reply": "\n".join(lines), "source": "deterministic_chat", "analysis": analysis}

    # Default helpful summary + follow-up prompts
    return {
        "reply": (
            f"For **{m_lbl}**, you recorded **{format_inr(s['total_income'])}** in income, "
            f"**{format_inr(s['total_expenses'])}** in expenses, and a net balance of "
            f"**{format_inr(s['net_balance'])}** (estimated surplus rate: "
            f"**{format_pct(s['surplus_rate'], not_set_label='N/A')}**).\n\n"
            "Try asking specifically about a **category** (e.g., *\"How much did I spend on Food?\"*), "
            "**budgets**, **savings goals**, **subscriptions**, **month-over-month trends**, or "
            "**ways to reduce spending**."
        ),
        "source": "deterministic_chat",
        "analysis": analysis,
    }


def generate_ollama_chat_reply(
    question: str,
    base_result: dict[str, Any],
    model: str = DEFAULT_OLLAMA_MODEL,
    base_url: str = DEFAULT_OLLAMA_URL,
    timeout: float = 40.0,
) -> dict[str, Any]:
    """Optionally polish/expand a chatbot answer using local Ollama with verified numbers only."""
    status = check_ollama_status(base_url=base_url)
    if not status["available"]:
        return {
            "reply": base_result["reply"],
            "mode": "rule_based_fallback",
            "note": f"Ollama unavailable — answered deterministically from local SQLite.",
        }

    models = status["models"]
    target_model = model.strip()
    if models:
        matched = next(
            (m for m in models if m == target_model or m.startswith(target_model + ":")),
            None,
        )
        if not matched:
            return {
                "reply": base_result["reply"],
                "mode": "rule_based_fallback",
                "note": f"Model '{target_model}' not installed — answered deterministically.",
            }
        target_model = matched
    else:
        return {
            "reply": base_result["reply"],
            "mode": "rule_based_fallback",
            "note": "No Ollama models installed — answered deterministically.",
        }

    system_prompt, summary_prompt = _build_safe_ollama_prompt(base_result["analysis"])
    chat_prompt = (
        f"{summary_prompt}\n\n"
        f"Verified Python answer to the user's question:\n{base_result['reply']}\n\n"
        f"User question: {question}\n"
        "Respond concisely (under 140 words) in friendly, educational English using ONLY the exact numbers above."
    )
    payload = {
        "model": target_model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": chat_prompt},
        ],
        "stream": False,
        "options": {"temperature": 0.2},
    }
    url = _normalize_ollama_url(base_url) + "/api/chat"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        text = (body.get("message", {}) or {}).get("content", "").strip()
        if not text:
            return {
                "reply": base_result["reply"],
                "mode": "rule_based_fallback",
                "note": "Ollama returned an empty response — showing verified Python reply.",
            }
        return {
            "reply": text,
            "mode": f"ollama:{target_model}",
            "note": f"Enhanced locally by Ollama ({target_model}) using verified Python totals.",
        }
    except Exception:
        return {
            "reply": base_result["reply"],
            "mode": "rule_based_fallback",
            "note": "Ollama request failed — showing verified Python reply.",
        }
