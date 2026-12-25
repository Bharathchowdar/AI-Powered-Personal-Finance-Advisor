"""Module 7: Financial Analytics & Downloadable Reports."""

from __future__ import annotations

from datetime import date

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from database import get_budgets_df, get_savings_goals_df, get_transactions_df
from finance_engine import (
    calculate_budget_status,
    calculate_category_breakdown,
    calculate_monthly_trends,
    calculate_savings_goal_progress,
    calculate_summary,
    dataframe_to_csv_bytes,
    filter_df_by_date_range,
)
from utils import (
    CHART_PALETTE,
    EDUCATIONAL_DISCLAIMER,
    THEME_COLORS,
    escape_html,
    format_inr,
    format_pct,
    month_label,
    render_empty_state,
    render_hero,
    render_kpi_card,
    style_plotly_fig,
)

st.markdown(
    render_hero(
        "Financial Analytics",
        "Interactive visual reports across income, expenses, budgets, and savings goals with CSV report exports.",
        badge_text="Module 7 • Plotly Interactive Charts",
    ),
    unsafe_allow_html=True,
)

all_tx_df = get_transactions_df()
budgets_df = get_budgets_df()
goals_df = get_savings_goals_df()

if all_tx_df.empty and goals_df.empty:
    st.markdown(
        render_empty_state(
            "📈",
            "No data to analyze yet",
            "Add transactions or load the fictional sample dataset from CSV & Data Management to explore trends and reports.",
        ),
        unsafe_allow_html=True,
    )
    st.stop()

if not all_tx_df.empty:
    min_d = date.fromisoformat(str(all_tx_df["date"].min()))
    max_d = date.fromisoformat(str(all_tx_df["date"].max()))
    f1, f2, f3 = st.columns([1.2, 1.2, 1.6])
    with f1:
        start_d = st.date_input("Start Date", value=min_d, key="ana_start")
    with f2:
        end_d = st.date_input("End Date", value=max_d, key="ana_end")
    with f3:
        st.write("")
        if start_d <= end_d:
            filtered_tx = filter_df_by_date_range(all_tx_df, start_d.isoformat(), end_d.isoformat())
        else:
            st.error("Start date must be on or before end date.")
            filtered_tx = all_tx_df.iloc[0:0]
else:
    filtered_tx = all_tx_df
    start_d = end_d = date.today()

summary = calculate_summary(filtered_tx)
trends_df = calculate_monthly_trends(filtered_tx)
exp_cat_df = calculate_category_breakdown(filtered_tx, tx_type="expense")
inc_cat_df = calculate_category_breakdown(filtered_tx, tx_type="income")

# Summary KPIs
k1, k2, k3, k4 = st.columns(4)
with k1:
    st.markdown(
        render_kpi_card("Period Income", format_inr(summary["total_income"]), f"{summary['income_count']} entries", accent="green"),
        unsafe_allow_html=True,
    )
with k2:
    st.markdown(
        render_kpi_card("Period Expenses", format_inr(summary["total_expenses"]), f"{summary['expense_count']} entries", accent="navy"),
        unsafe_allow_html=True,
    )
with k3:
    st.markdown(
        render_kpi_card(
            "Net Balance",
            format_inr(summary["net_balance"]),
            "Recorded income − expenses",
            accent="green" if summary["net_balance"] >= 0 else "red",
        ),
        unsafe_allow_html=True,
    )
with k4:
    st.markdown(
        render_kpi_card(
            "Estimated Surplus Rate",
            format_pct(summary["surplus_rate"], not_set_label="N/A"),
            "Not actual money saved",
            accent="blue",
        ),
        unsafe_allow_html=True,
    )

st.write("")

# Row 1: Income vs Expense & Net Balance Trend
tab_ov, tab_dist, tab_bud, tab_sav = st.tabs(
    ["📊 Income vs Expense", "🥧 Spending Distribution", "🎯 Budget Comparison", "🏦 Savings Progress"]
)

with tab_ov:
    if trends_df.empty:
        st.info("No transactions inside the selected date range.")
    else:
        fig_ie = go.Figure()
        fig_ie.add_trace(
            go.Bar(
                name="Income",
                x=trends_df["month_label"],
                y=trends_df["income"],
                marker_color=THEME_COLORS["green"],
                hovertemplate="<b>%{x}</b><br>Income: Rs. %{y:,.2f}<extra></extra>",
            )
        )
        fig_ie.add_trace(
            go.Bar(
                name="Expenses",
                x=trends_df["month_label"],
                y=trends_df["expenses"],
                marker_color=THEME_COLORS["navy"],
                hovertemplate="<b>%{x}</b><br>Expenses: Rs. %{y:,.2f}<extra></extra>",
            )
        )
        fig_ie.add_trace(
            go.Scatter(
                name="Net Balance",
                x=trends_df["month_label"],
                y=trends_df["net_balance"],
                mode="lines+markers",
                line=dict(color=THEME_COLORS["blue"], width=3),
                hovertemplate="<b>%{x}</b><br>Net Balance: Rs. %{y:,.2f}<extra></extra>",
            )
        )
        fig_ie.update_layout(barmode="group", yaxis_tickprefix="Rs. ", yaxis_tickformat=",.0f")
        style_plotly_fig(fig_ie, height=390, title="Monthly Income vs Expenses & Net Balance")
        st.plotly_chart(fig_ie, width="stretch")

        # Numeric table + Download
        show_t = trends_df.copy()
        show_t["Income"] = show_t["income"].apply(format_inr)
        show_t["Expenses"] = show_t["expenses"].apply(format_inr)
        show_t["Net Balance"] = show_t["net_balance"].apply(format_inr)
        show_t["Estimated Surplus Rate"] = show_t["surplus_rate"].apply(
            lambda v: format_pct(v, not_set_label="N/A")
        )
        st.dataframe(
            show_t[["month_label", "Income", "Expenses", "Net Balance", "Estimated Surplus Rate"]].rename(
                columns={"month_label": "Month"}
            ),
            width="stretch",
            hide_index=True,
        )
        st.download_button(
            "⬇️ Download Monthly Summary Report (CSV)",
            data=dataframe_to_csv_bytes(
                trends_df,
                ["month", "income", "expenses", "net_balance", "surplus_rate"],
            ),
            file_name=f"finwise_monthly_report_{start_d}_{end_d}.csv",
            mime="text/csv",
        )

with tab_dist:
    c1, c2 = st.columns(2)
    with c1:
        if exp_cat_df.empty:
            st.info("No expenses in selected range.")
        else:
            fig_ep = px.pie(
                exp_cat_df,
                names="category",
                values="amount",
                hole=0.52,
                color_discrete_sequence=CHART_PALETTE,
            )
            fig_ep.update_traces(
                hovertemplate="<b>%{label}</b><br>Rs. %{value:,.2f} (%{percent})<extra></extra>"
            )
            style_plotly_fig(fig_ep, height=360, title="Expense Distribution")
            st.plotly_chart(fig_ep, width="stretch")
    with c2:
        if inc_cat_df.empty:
            st.info("No income in selected range.")
        else:
            fig_ip = px.bar(
                inc_cat_df,
                x="category",
                y="amount",
                color="category",
                color_discrete_sequence=[THEME_COLORS["green"], THEME_COLORS["navy"], THEME_COLORS["blue_light"], THEME_COLORS["blue"], "#808080"],
                text="share_pct",
            )
            fig_ip.update_traces(
                texttemplate="%{text:.1f}%",
                textposition="outside",
                hovertemplate="<b>%{x}</b><br>Rs. %{y:,.2f}<extra></extra>",
            )
            fig_ip.update_layout(showlegend=False, yaxis_tickprefix="Rs. ", yaxis_tickformat=",.0f")
            style_plotly_fig(fig_ip, height=360, title="Income Sources Breakdown")
            st.plotly_chart(fig_ip, width="stretch")

    if not exp_cat_df.empty:
        tbl_e = exp_cat_df.copy()
        tbl_e["Amount"] = tbl_e["amount"].apply(format_inr)
        tbl_e["Share"] = tbl_e["share_pct"].apply(lambda v: f"{v:.1f}%")
        st.dataframe(
            tbl_e.rename(columns={"category": "Category", "count": "Transactions"})[
                ["Category", "Transactions", "Amount", "Share"]
            ],
            width="stretch",
            hide_index=True,
        )
        st.download_button(
            "⬇️ Download Expense Category Report (CSV)",
            data=dataframe_to_csv_bytes(exp_cat_df, ["category", "amount", "count", "share_pct"]),
            file_name=f"finwise_category_report_{start_d}_{end_d}.csv",
            mime="text/csv",
        )

with tab_bud:
    if budgets_df.empty:
        st.info("No monthly budgets configured yet. Visit Budgets to add category limits.")
    else:
        b_months = sorted(budgets_df["month"].unique().tolist(), reverse=True)
        chosen_bm = st.selectbox("Select Budget Month", options=b_months, format_func=month_label, key="ana_bud_m")
        b_status = calculate_budget_status(all_tx_df, budgets_df, chosen_bm)
        active_b = b_status.loc[(b_status["budget_limit"] > 0) | (b_status["actual_spending"] > 0)]
        if active_b.empty:
            st.info(f"No budget or spending records for {month_label(chosen_bm)}.")
        else:
            fig_b = go.Figure()
            fig_b.add_trace(
                go.Bar(name="Budget Limit", x=active_b["category"], y=active_b["budget_limit"], marker_color=THEME_COLORS["blue"])
            )
            fig_b.add_trace(
                go.Bar(
                    name="Actual Spending",
                    x=active_b["category"],
                    y=active_b["actual_spending"],
                    marker_color=[
                        THEME_COLORS["red"] if s == "Exceeded" else THEME_COLORS["green"]
                        for s in active_b["status"]
                    ],
                )
            )
            fig_b.update_layout(barmode="group", yaxis_tickprefix="Rs. ", yaxis_tickformat=",.0f")
            style_plotly_fig(fig_b, height=370, title=f"Budget vs Actual — {month_label(chosen_bm)}")
            st.plotly_chart(fig_b, width="stretch")

            b_disp = active_b.copy()
            b_disp["Budget"] = b_disp["budget_limit"].apply(lambda v: format_inr(v) if v > 0 else "Not set")
            b_disp["Actual"] = b_disp["actual_spending"].apply(format_inr)
            b_disp["Utilization"] = b_disp["utilization_pct"].apply(format_pct)
            b_disp["Overspent"] = b_disp["overspent"].apply(format_inr)
            st.dataframe(
                b_disp[["category", "Budget", "Actual", "Utilization", "Overspent", "status"]].rename(
                    columns={"category": "Category", "status": "Status"}
                ),
                width="stretch",
                hide_index=True,
            )
            st.download_button(
                "⬇️ Download Budget Comparison Report (CSV)",
                data=dataframe_to_csv_bytes(active_b),
                file_name=f"finwise_budget_report_{chosen_bm}.csv",
                mime="text/csv",
            )

with tab_sav:
    if goals_df.empty:
        st.info("No savings goals created yet. Visit Savings Goals to add your first goal.")
    else:
        rows = []
        for _, g in goals_df.iterrows():
            p = calculate_savings_goal_progress(g["saved_amount"], g["target_amount"], str(g["target_date"]))
            rows.append(
                {
                    "Goal": g["title"],
                    "Saved": float(g["saved_amount"]),
                    "Remaining": float(p["remaining"]),
                    "Target": float(g["target_amount"]),
                    "Progress %": float(p["progress_pct"] or 0.0),
                    "Target Date": g["target_date"],
                }
            )
        fig_s = go.Figure()
        fig_s.add_trace(
            go.Bar(
                name="Recorded Savings",
                x=[r["Goal"] for r in rows],
                y=[r["Saved"] for r in rows],
                marker_color=THEME_COLORS["green"],
                hovertemplate="<b>%{x}</b><br>Saved: Rs. %{y:,.2f}<extra></extra>",
            )
        )
        fig_s.add_trace(
            go.Bar(
                name="Remaining",
                x=[r["Goal"] for r in rows],
                y=[r["Remaining"] for r in rows],
                marker_color="#DCE4F0",
                hovertemplate="<b>%{x}</b><br>Remaining: Rs. %{y:,.2f}<extra></extra>",
            )
        )
        fig_s.update_layout(barmode="stack", yaxis_tickprefix="Rs. ", yaxis_tickformat=",.0f")
        style_plotly_fig(fig_s, height=360, title="Savings Goal Progress (Recorded vs Remaining)")
        st.plotly_chart(fig_s, width="stretch")

        s_df = pd.DataFrame(rows)
        st.dataframe(s_df, width="stretch", hide_index=True)

# Full filtered transactions CSV export
if not filtered_tx.empty:
    st.markdown("#### Export Filtered Transactions")
    st.download_button(
        "⬇️ Export Filtered Transactions (CSV)",
        data=dataframe_to_csv_bytes(filtered_tx, ["id", "date", "type", "category", "amount", "description"]),
        file_name=f"finwise_transactions_{start_d}_{end_d}.csv",
        mime="text/csv",
    )

st.markdown(
    f'<div class="fw-disclaimer">ℹ️ {escape_html(EDUCATIONAL_DISCLAIMER)}</div>',
    unsafe_allow_html=True,
)
