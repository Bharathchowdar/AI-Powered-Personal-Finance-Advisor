"""Module 4: Budget Management."""

from __future__ import annotations

import math

import plotly.graph_objects as go
import streamlit as st

from database import (
    copy_budgets_to_month,
    delete_budget,
    get_available_months,
    get_budgets_df,
    get_transactions_df,
    upsert_budget,
)
from finance_engine import calculate_budget_status, calculate_overall_budget_summary
from utils import (
    EDUCATIONAL_DISCLAIMER,
    EXPENSE_CATEGORIES,
    THEME_COLORS,
    current_month_key,
    escape_html,
    format_inr,
    format_pct,
    month_label,
    previous_month_key,
    render_hero,
    render_kpi_card,
    render_progress_bar,
    style_plotly_fig,
)

st.markdown(
    render_hero(
        "Budget Management",
        "Set monthly category budgets, monitor utilization, and catch overspending before it snowballs.",
        badge_text="Module 4 • Zero-Safe Alerts",
    ),
    unsafe_allow_html=True,
)

if "budget_flash" in st.session_state:
    kind, msg = st.session_state.pop("budget_flash")
    getattr(st, kind)(msg)

all_tx_df = get_transactions_df()
all_budgets_df = get_budgets_df()

# Month options include existing months, current month, and previous month
known_months = set(get_available_months())
cur_m = current_month_key()
known_months.add(cur_m)
known_months.add(previous_month_key(cur_m))
month_options = sorted(known_months, reverse=True)

c_m1, c_m2, c_m3 = st.columns([1.2, 1.3, 1.5])
with c_m1:
    sel_month = st.selectbox(
        "Budget Month",
        options=month_options,
        format_func=month_label,
        key="budget_month_select",
    )
with c_m2:
    prev_m = previous_month_key(sel_month)
    prev_budgets = all_budgets_df.loc[all_budgets_df["month"] == prev_m] if not all_budgets_df.empty else all_budgets_df
    st.write("")
    if st.button(
        f"📋 Copy from {month_label(prev_m)}",
        disabled=prev_budgets.empty,
        width="stretch",
    ):
        copied = copy_budgets_to_month(prev_m, sel_month)
        st.session_state["budget_flash"] = (
            "success",
            f"Copied {copied} budget limit(s) from {month_label(prev_m)} to {month_label(sel_month)}.",
        )
        st.rerun()
with c_m3:
    st.caption(
        "Tip: A budget of **Rs. 0.00** or an unset category safely displays **'Not set'** instead of dividing by zero."
    )

status_df = calculate_budget_status(all_tx_df, all_budgets_df, sel_month)
overall = calculate_overall_budget_summary(status_df)

# Overview KPI row
k1, k2, k3, k4 = st.columns(4)
with k1:
    st.markdown(
        render_kpi_card(
            "Total Budget Limit",
            format_inr(overall["total_budget"]),
            f"{overall['configured_categories']} category(ies) set",
            accent="navy",
        ),
        unsafe_allow_html=True,
    )
with k2:
    st.markdown(
        render_kpi_card(
            "Spent (Budgeted Cats)",
            format_inr(overall["spent_in_budgeted"]),
            f"For {month_label(sel_month)}",
            accent="blue",
        ),
        unsafe_allow_html=True,
    )
with k3:
    rem_val = overall["total_remaining"]
    if rem_val is None:
        rem_display, rem_accent, rem_sub, rem_cls = "Not set", "amber", "No limits configured", ""
    elif rem_val < 0:
        rem_display, rem_accent, rem_sub, rem_cls = (
            format_inr(abs(rem_val)),
            "red",
            "Total over budget",
            "neg",
        )
        rem_label = "Over Budget Amount"
    else:
        rem_display, rem_accent, rem_sub, rem_cls = (
            format_inr(rem_val),
            "green",
            "Remaining across set budgets",
            "pos",
        )
    st.markdown(
        render_kpi_card(
            "Over Budget Amount" if (rem_val is not None and rem_val < 0) else "Remaining Budget",
            rem_display,
            rem_sub,
            accent=rem_accent,
            sub_class=rem_cls,
        ),
        unsafe_allow_html=True,
    )
with k4:
    util = overall["utilization_pct"]
    util_accent = (
        "amber"
        if util is None
        else ("red" if util > 100 else ("amber" if util >= 80 else "green"))
    )
    st.markdown(
        render_kpi_card(
            "Overall Utilization",
            format_pct(util, not_set_label="Not set"),
            f"{overall['exceeded_count']} exceeded • {overall['near_limit_count']} near limit",
            accent=util_accent,
            sub_class="neg" if overall["exceeded_count"] > 0 else ("warn" if overall["near_limit_count"] > 0 else ""),
        ),
        unsafe_allow_html=True,
    )

st.write("")

# Set / Modify Category Budget Form + Quick Bulk Editor
tab_status, tab_set = st.tabs(["📊 Utilization & Alerts", "⚙️ Set / Edit Budgets"])

with tab_status:
    exceeded = status_df.loc[status_df["status"] == "Exceeded"]
    if not exceeded.empty:
        for _, r in exceeded.iterrows():
            st.error(
                f"🚨 **Budget Exceeded!** **{r['category']}** — "
                f"Budget = {format_inr(r['budget_limit'])} | "
                f"Actual Spending = {format_inr(r['actual_spending'])} | "
                f"Overspending Amount = **{format_inr(r['overspent'])}** | "
                f"Budget Utilization = **{r['utilization_pct']:.1f}%**"
            )

    # Interactive Budget vs Actual Chart
    chart_df = status_df.loc[(status_df["budget_limit"] > 0) | (status_df["actual_spending"] > 0)]
    if not chart_df.empty:
        fig = go.Figure()
        fig.add_trace(
            go.Bar(
                name="Budget Limit",
                x=chart_df["category"],
                y=chart_df["budget_limit"],
                marker_color=THEME_COLORS["blue"],
                hovertemplate="<b>%{x}</b><br>Budget: Rs. %{y:,.2f}<extra></extra>",
            )
        )
        fig.add_trace(
            go.Bar(
                name="Actual Spending",
                x=chart_df["category"],
                y=chart_df["actual_spending"],
                marker_color=[
                    THEME_COLORS["red"] if s == "Exceeded" else (THEME_COLORS["amber"] if s == "Near Limit" else THEME_COLORS["green"])
                    for s in chart_df["status"]
                ],
                hovertemplate="<b>%{x}</b><br>Actual: Rs. %{y:,.2f}<extra></extra>",
            )
        )
        fig.update_layout(barmode="group", yaxis_tickprefix="Rs. ", yaxis_tickformat=",.0f")
        style_plotly_fig(fig, height=340, title=f"Budget vs Actual Spending — {month_label(sel_month)}")
        st.plotly_chart(fig, width="stretch")

    # Category cards with progress bars
    st.markdown("#### Category Budget Breakdown")
    left, right = st.columns(2)
    for idx, row in status_df.iterrows():
        cat = str(row["category"])
        limit = float(row["budget_limit"])
        actual = float(row["actual_spending"])
        util_pct = row["utilization_pct"]
        status = str(row["status"])
        overspent = float(row["overspent"])
        rem = row["remaining"]

        if status == "Exceeded":
            bar_color, badge_cls = THEME_COLORS["red"], "fw-badge-red"
            detail_line = f"Budget Exceeded! Overspending = {format_inr(overspent)} | Utilization = {util_pct:.1f}%"
        elif status == "Near Limit":
            bar_color, badge_cls = THEME_COLORS["amber"], "fw-badge-amber"
            detail_line = f"Remaining = {format_inr(rem)} | Utilization = {util_pct:.1f}%"
        elif status == "On Track":
            bar_color, badge_cls = THEME_COLORS["green"], "fw-badge-green"
            detail_line = f"Remaining = {format_inr(rem)} | Utilization = {util_pct:.1f}%"
        else:
            bar_color, badge_cls = "#CFD9E8", "fw-badge-blue"
            detail_line = "Utilization: Not set (add a positive limit to track)"

        pct_for_bar = (
            float(util_pct)
            if util_pct is not None and not (isinstance(util_pct, float) and math.isnan(util_pct))
            else 0.0
        )
        detail_html = (
            f'<div style="font-size:0.8rem;color:{bar_color};font-weight:700;">{escape_html(detail_line)}</div>'
            if status == "Exceeded"
            else f'<div class="fw-item-foot">{escape_html(detail_line)}</div>'
        )
        budget_text = format_inr(limit) if limit > 0 else "Not set"
        card_html = (
            f'<div class="fw-card" style="padding:1.1rem 1.3rem;margin-bottom:0.85rem;">'
            f'<div style="display:flex;justify-content:space-between;align-items:center;gap:0.5rem;">'
            f'<strong class="fw-item-title">{escape_html(cat)}</strong>'
            f'<span class="fw-badge {badge_cls}">{escape_html(status)}</span>'
            f"</div>"
            f'<div class="fw-item-meta">'
            f'Actual: <strong>{format_inr(actual)}</strong> &nbsp;|&nbsp; '
            f'Budget: <strong>{budget_text}</strong>'
            f"</div>"
            f"{render_progress_bar(pct_for_bar, bar_color)}"
            f"{detail_html}"
            f"</div>"
        )
        with (left if idx % 2 == 0 else right):
            st.markdown(card_html, unsafe_allow_html=True)

with tab_set:
    st.subheader(f"Set Monthly Budgets for {month_label(sel_month)}")
    st.caption("Enter positive limits for categories you want to track. Set to 0 to clear/disable a limit.")

    current_limits = {
        str(r["category"]): float(r["budget_limit"])
        for _, r in status_df.iterrows()
    }

    with st.form("bulk_budget_form"):
        new_limits: dict[str, float] = {}
        cols = st.columns(2)
        for idx, cat in enumerate(EXPENSE_CATEGORIES):
            with cols[idx % 2]:
                new_limits[cat] = st.number_input(
                    f"{cat} (Rs.)",
                    min_value=0.0,
                    value=current_limits.get(cat, 0.0),
                    step=500.0,
                    format="%.2f",
                    key=f"bud_in_{sel_month}_{cat}",
                )
        if st.form_submit_button("💾 Save All Budgets", type="primary"):
            try:
                saved_count = 0
                for cat, lim in new_limits.items():
                    if lim > 0:
                        upsert_budget(sel_month, cat, lim)
                        saved_count += 1
                    elif current_limits.get(cat, 0.0) > 0 and lim == 0:
                        upsert_budget(sel_month, cat, 0.0)
                st.session_state["budget_flash"] = (
                    "success",
                    f"Updated budgets for {month_label(sel_month)} ({saved_count} active category limit(s)).",
                )
                st.rerun()
            except Exception as exc:
                st.error(f"Could not save budgets: {exc}")

    # Remove a specific category budget with confirmation
    active_cats = [c for c, v in current_limits.items() if v > 0]
    if active_cats:
        st.markdown("#### Remove a Category Budget")
        rc1, rc2 = st.columns([2, 1])
        with rc1:
            rem_cat = st.selectbox("Select category to remove", options=active_cats, key="bud_rm_cat")
        with rc2:
            st.write("")
            if st.button("🗑️ Remove Limit", key="bud_rm_btn"):
                st.session_state["bud_confirm_rm"] = (sel_month, rem_cat)
                st.rerun()

        if st.session_state.get("bud_confirm_rm") == (sel_month, rem_cat):
            st.warning(f"Remove the {month_label(sel_month)} budget limit for **{rem_cat}**?")
            cc1, cc2, _ = st.columns([1, 1, 3])
            with cc1:
                if st.button("✅ Confirm Remove", type="primary", key="bud_rm_yes"):
                    delete_budget(sel_month, rem_cat)
                    st.session_state.pop("bud_confirm_rm", None)
                    st.session_state["budget_flash"] = (
                        "success",
                        f"Removed budget limit for {rem_cat} ({month_label(sel_month)}).",
                    )
                    st.rerun()
            with cc2:
                if st.button("Cancel", key="bud_rm_no"):
                    st.session_state.pop("bud_confirm_rm", None)
                    st.rerun()

st.markdown(
    f'<div class="fw-disclaimer">ℹ️ {escape_html(EDUCATIONAL_DISCLAIMER)}</div>',
    unsafe_allow_html=True,
)
