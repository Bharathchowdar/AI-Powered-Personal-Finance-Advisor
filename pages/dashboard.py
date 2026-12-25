"""Module 1: Home Dashboard."""

from __future__ import annotations

import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from ai_advisor import generate_rule_based_insights
from database import get_available_months, get_budgets_df, get_savings_goals_df, get_transactions_df
from finance_engine import (
    calculate_budget_status,
    calculate_category_breakdown,
    calculate_daily_spending_trend,
    calculate_monthly_trends,
    calculate_overall_budget_summary,
    calculate_overall_savings_summary,
    calculate_summary,
    filter_df_by_month,
)
from utils import (
    APP_NAME,
    CHART_PALETTE,
    DATA_SOURCE_NOTE,
    EDUCATIONAL_DISCLAIMER,
    THEME_COLORS,
    current_month_key,
    escape_html,
    format_inr,
    format_pct,
    month_label,
    render_empty_state,
    render_hero,
    render_insight_card,
    render_kpi_card,
    style_plotly_fig,
)

# Load live data from SQLite
all_tx_df = get_transactions_df()
budgets_df = get_budgets_df()
goals_df = get_savings_goals_df()
months = get_available_months()
default_month = months[0] if months else current_month_key()
if default_month not in months:
    months = [default_month] + months

# Header row with month selector
st.markdown(
    render_hero(
        f"{APP_NAME} Dashboard",
        "Your personal finance command center — income, expenses, budgets, savings goals & explainable insights.",
        badge_text="Local SQLite • Live Data",
    ),
    unsafe_allow_html=True,
)

if all_tx_df.empty and goals_df.empty and budgets_df.empty:
    st.markdown(
        render_empty_state(
            "📊",
            "Welcome to FinWise AI — Your workspace is ready!",
            "Your local database starts empty by design so only your records appear here. "
            "Add your first income or expense, or load the fictional demo dataset from CSV & Data Management.",
        ),
        unsafe_allow_html=True,
    )
    c1, c2, c3, c4 = st.columns([1, 1.3, 1.3, 1])
    with c2:
        if st.button("➕ Add Income / Expenses", type="primary", width="stretch"):
            st.switch_page("pages/income.py")
    with c3:
        if st.button("📂 Load Demo Data / Import CSV", width="stretch"):
            st.switch_page("pages/data_management.py")
    st.markdown(
        f'<div class="fw-disclaimer">ℹ️ {escape_html(DATA_SOURCE_NOTE)}</div>',
        unsafe_allow_html=True,
    )
    st.stop()

col_sel, col_info = st.columns([1.2, 3.0])
with col_sel:
    selected_month = st.selectbox(
        "Dashboard Month",
        options=months,
        format_func=month_label,
        key="dash_month_select",
    )
with col_info:
    st.caption(
        f"Showing recorded figures for **{month_label(selected_month)}** based solely on local entries."
    )

# Compute deterministic metrics for selected month
month_tx = filter_df_by_month(all_tx_df, selected_month)
summary = calculate_summary(month_tx)
cat_df = calculate_category_breakdown(month_tx, tx_type="expense")
budget_status_df = calculate_budget_status(all_tx_df, budgets_df, selected_month)
budget_summary = calculate_overall_budget_summary(budget_status_df)
savings_summary = calculate_overall_savings_summary(goals_df)
trends_df = calculate_monthly_trends(all_tx_df)
daily_df = calculate_daily_spending_trend(month_tx)

# Top 6 KPI Cards (3x2 grid for generous spacing and readability)
k1, k2, k3 = st.columns(3)
with k1:
    st.markdown(
        render_kpi_card(
            "Total Monthly Income",
            format_inr(summary["total_income"]),
            f"{summary['income_count']} income record(s)",
            accent="green",
            sub_class="pos" if summary["total_income"] > 0 else "",
        ),
        unsafe_allow_html=True,
    )
with k2:
    st.markdown(
        render_kpi_card(
            "Total Monthly Expenses",
            format_inr(summary["total_expenses"]),
            f"{summary['expense_count']} expense record(s)",
            accent="red" if summary["total_expenses"] > summary["total_income"] and summary["total_income"] > 0 else "navy",
            sub_class="neg" if summary["total_expenses"] > summary["total_income"] and summary["total_income"] > 0 else "",
        ),
        unsafe_allow_html=True,
    )
with k3:
    bal = summary["net_balance"]
    bal_accent = "green" if bal >= 0 else "red"
    bal_sub = "Income minus expenses (not bank balance)" if bal >= 0 else "Deficit: spending exceeded income"
    st.markdown(
        render_kpi_card(
            "Monthly Net Balance",
            format_inr(bal),
            bal_sub,
            accent=bal_accent,
            sub_class="pos" if bal > 0 else ("neg" if bal < 0 else ""),
        ),
        unsafe_allow_html=True,
    )

st.write("")
k4, k5, k6 = st.columns(3)
with k4:
    surplus_pct = summary["surplus_rate"]
    surplus_display = format_pct(surplus_pct, not_set_label="N/A (No income)")
    surplus_sub = (
        "Estimated surplus rate (not cash saved)"
        if surplus_pct is not None
        else "Add income to calculate surplus rate"
    )
    st.markdown(
        render_kpi_card(
            "Estimated Surplus Rate",
            surplus_display,
            surplus_sub,
            accent="blue" if (surplus_pct is None or surplus_pct >= 0) else "red",
            sub_class="pos" if (surplus_pct is not None and surplus_pct >= 20) else ("neg" if (surplus_pct is not None and surplus_pct < 0) else ""),
        ),
        unsafe_allow_html=True,
    )
with k5:
    goal_pct = savings_summary["overall_progress_pct"]
    goal_display = format_pct(goal_pct, not_set_label="No goals yet")
    goal_sub = (
        f"{format_inr(savings_summary['total_saved'])} of {format_inr(savings_summary['total_target'])} recorded"
        if savings_summary["goal_count"] > 0
        else "Create a goal to track recorded savings"
    )
    st.markdown(
        render_kpi_card(
            "Savings Goal Progress",
            goal_display,
            goal_sub,
            accent="green",
            sub_class="pos" if (goal_pct is not None and goal_pct > 0) else "",
        ),
        unsafe_allow_html=True,
    )
with k6:
    bud_pct = budget_summary["utilization_pct"]
    bud_display = format_pct(bud_pct, not_set_label="Not set")
    if bud_pct is None:
        bud_sub = "Set monthly category budgets to monitor"
        bud_accent, bud_sub_cls = "amber", ""
    elif budget_summary["exceeded_count"] > 0:
        bud_sub = f"{budget_summary['exceeded_count']} category(ies) exceeded"
        bud_accent, bud_sub_cls = "red", "neg"
    elif bud_pct >= 80:
        bud_sub = f"Budget: {format_inr(budget_summary['total_budget'])}"
        bud_accent, bud_sub_cls = "amber", "warn"
    else:
        bud_sub = f"Remaining: {format_inr(budget_summary['total_remaining'])}"
        bud_accent, bud_sub_cls = "green", "pos"
    st.markdown(
        render_kpi_card(
            "Budget Utilization",
            bud_display,
            bud_sub,
            accent=bud_accent,
            sub_class=bud_sub_cls,
        ),
        unsafe_allow_html=True,
    )

# Budget warning banner if any category is exceeded or near limit
exceeded_rows = budget_status_df.loc[budget_status_df["status"] == "Exceeded"]
near_rows = budget_status_df.loc[budget_status_df["status"] == "Near Limit"]
if not exceeded_rows.empty:
    msgs = [
        f"**{r['category']}**: exceeded by {format_inr(r['overspent'])} ({r['utilization_pct']:.1f}% used)"
        for _, r in exceeded_rows.iterrows()
    ]
    st.error("🚨 **Budget Exceeded Alert:** " + "  •  ".join(msgs))
elif not near_rows.empty:
    msgs = [
        f"**{r['category']}**: {r['utilization_pct']:.1f}% used ({format_inr(r['remaining'])} left)"
        for _, r in near_rows.iterrows()
    ]
    st.warning("⚠️ **Approaching Budget Limit:** " + "  •  ".join(msgs))

st.write("")

# Charts Row 1: Monthly Income vs Expenses + Category Donut
ch1, ch2 = st.columns([1.35, 1])
with ch1:
    st.markdown('<div class="fw-card"><div class="fw-card-title">Monthly Income vs Expenses</div>', unsafe_allow_html=True)
    if trends_df.empty:
        st.info("No monthly transactions yet.")
    else:
        fig_bar = go.Figure()
        fig_bar.add_trace(
            go.Bar(
                name="Income",
                x=trends_df["month_label"],
                y=trends_df["income"],
                marker_color=THEME_COLORS["green"],
                hovertemplate="<b>%{x}</b><br>Income: Rs. %{y:,.2f}<extra></extra>",
            )
        )
        fig_bar.add_trace(
            go.Bar(
                name="Expenses",
                x=trends_df["month_label"],
                y=trends_df["expenses"],
                marker_color=THEME_COLORS["navy"],
                hovertemplate="<b>%{x}</b><br>Expenses: Rs. %{y:,.2f}<extra></extra>",
            )
        )
        fig_bar.update_layout(barmode="group", yaxis_tickprefix="Rs. ", yaxis_tickformat=",.0f")
        style_plotly_fig(fig_bar, height=330)
        st.plotly_chart(fig_bar, width="stretch")
    st.markdown("</div>", unsafe_allow_html=True)

with ch2:
    st.markdown(
        f'<div class="fw-card"><div class="fw-card-title">Expense Mix — {escape_html(month_label(selected_month))}</div>',
        unsafe_allow_html=True,
    )
    if cat_df.empty:
        st.info(f"No expenses recorded for {month_label(selected_month)}.")
    else:
        fig_pie = px.pie(
            cat_df,
            names="category",
            values="amount",
            hole=0.56,
            color_discrete_sequence=CHART_PALETTE,
        )
        fig_pie.update_traces(
            textposition="inside",
            textinfo="percent",
            hovertemplate="<b>%{label}</b><br>Rs. %{value:,.2f} (%{percent})<extra></extra>",
        )
        style_plotly_fig(fig_pie, height=330)
        fig_pie.update_layout(
            legend=dict(orientation="h", yanchor="top", y=-0.05, xanchor="center", x=0.5),
            margin=dict(l=10, r=10, t=10, b=50),
        )
        st.plotly_chart(fig_pie, width="stretch")
    st.markdown("</div>", unsafe_allow_html=True)

# Chart Row 2: Daily Spending Trend + Recent Transactions
ch3, ch4 = st.columns([1.15, 1.25])
with ch3:
    st.markdown(
        f'<div class="fw-card"><div class="fw-card-title">Cumulative Spending Trend — {escape_html(month_label(selected_month))}</div>',
        unsafe_allow_html=True,
    )
    if daily_df.empty:
        st.info(f"No daily expense data for {month_label(selected_month)}.")
    else:
        fig_trend = go.Figure()
        fig_trend.add_trace(
            go.Scatter(
                x=daily_df["date"],
                y=daily_df["cumulative_expenses"],
                mode="lines+markers",
                name="Cumulative Spending",
                line=dict(color=THEME_COLORS["blue"], width=3),
                fill="tozeroy",
                fillcolor="rgba(34, 145, 199, 0.14)",
                hovertemplate="<b>%{x}</b><br>Cumulative: Rs. %{y:,.2f}<extra></extra>",
            )
        )
        fig_trend.update_layout(yaxis_tickprefix="Rs. ", yaxis_tickformat=",.0f")
        style_plotly_fig(fig_trend, height=300)
        st.plotly_chart(fig_trend, width="stretch")
    st.markdown("</div>", unsafe_allow_html=True)

with ch4:
    st.markdown(
        f'<div class="fw-card"><div class="fw-card-title">Recent Transactions ({escape_html(month_label(selected_month))})</div>',
        unsafe_allow_html=True,
    )
    if month_tx.empty:
        st.info(f"No transactions recorded for {month_label(selected_month)}.")
    else:
        recent = month_tx.head(8)[["date", "type", "category", "description", "amount"]].copy()
        recent["Type"] = recent["type"].str.title()
        recent["Amount"] = recent["amount"].apply(format_inr)
        recent = recent.rename(
            columns={"date": "Date", "category": "Category", "description": "Description"}
        )[["Date", "Type", "Category", "Amount", "Description"]]
        st.dataframe(recent, width="stretch", hide_index=True, height=282)
    st.markdown("</div>", unsafe_allow_html=True)

# AI Financial Insights Preview
st.markdown("### 🤖 AI Financial Insights")
analysis = generate_rule_based_insights(all_tx_df, budgets_df, goals_df, selected_month)
top_insights = analysis["insights"][:4]
ic1, ic2 = st.columns(2)
for idx, ins in enumerate(top_insights):
    with (ic1 if idx % 2 == 0 else ic2):
        st.markdown(render_insight_card(ins), unsafe_allow_html=True)

if len(analysis["insights"]) > 4:
    if st.button(f"View All {len(analysis['insights'])} Insights & Optional Ollama Explanation →"):
        st.switch_page("pages/ai_insights.py")

st.markdown(
    f'<div class="fw-disclaimer">ℹ️ <strong>Note:</strong> {escape_html(DATA_SOURCE_NOTE)} &nbsp;|&nbsp; '
    f'<strong>{escape_html(EDUCATIONAL_DISCLAIMER)}</strong></div>',
    unsafe_allow_html=True,
)
