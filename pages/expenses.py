"""Module 3: Expense Tracker."""

from __future__ import annotations

from datetime import date

import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from database import (
    add_transaction,
    bulk_insert_transactions,
    delete_transaction,
    get_existing_fingerprints,
    get_transactions_df,
    update_transaction,
)
from finance_engine import (
    calculate_category_breakdown,
    calculate_monthly_trends,
    calculate_summary,
    get_highest_spending_category,
    parse_csv_bytes,
    validate_csv_dataframe,
)
from utils import (
    CHART_PALETTE,
    EDUCATIONAL_DISCLAIMER,
    EXPENSE_CATEGORIES,
    THEME_COLORS,
    escape_html,
    format_inr,
    render_empty_state,
    render_hero,
    render_kpi_card,
    style_plotly_fig,
)

st.markdown(
    render_hero(
        "Expense Tracker",
        "Track daily spending, search and filter records, upload expense CSVs, and analyze category trends.",
        badge_text="Module 3 • Search, Filter & CSV",
    ),
    unsafe_allow_html=True,
)

if "expense_flash" in st.session_state:
    kind, msg = st.session_state.pop("expense_flash")
    getattr(st, kind)(msg)

tab_add, tab_manage, tab_csv, tab_summary = st.tabs(
    ["➕ Add Expense", "📋 View, Edit & Delete", "📤 Upload Expenses CSV", "📊 Expense Summaries"]
)

with tab_add:
    with st.form("add_expense_form", clear_on_submit=True):
        st.subheader("Add New Expense")
        c1, c2, c3 = st.columns(3)
        with c1:
            exp_date = st.date_input("Date *", value=date.today(), max_value=date.today())
        with c2:
            exp_cat = st.selectbox("Category *", options=list(EXPENSE_CATEGORIES))
        with c3:
            exp_amount = st.number_input(
                "Amount (Rs.) *",
                min_value=0.0,
                value=0.0,
                step=100.0,
                format="%.2f",
            )
        exp_desc = st.text_input(
            "Description",
            placeholder="e.g., Weekly groceries, electricity bill, metro pass",
            max_chars=250,
        )
        submitted = st.form_submit_button("💾 Save Expense", type="primary")
        if submitted:
            if exp_amount <= 0:
                st.error("Please enter an expense amount greater than Rs. 0.00.")
            else:
                try:
                    new_id = add_transaction(
                        tx_date=exp_date,
                        tx_type="expense",
                        category=exp_cat,
                        amount=exp_amount,
                        description=exp_desc,
                    )
                    st.session_state["expense_flash"] = (
                        "success",
                        f"Expense #{new_id} ({exp_cat} — {format_inr(exp_amount)}) saved successfully.",
                    )
                    st.rerun()
                except Exception as exc:
                    st.error(f"Could not save expense: {exc}")

with tab_manage:
    all_exp_df = get_transactions_df(tx_type="expense")
    if all_exp_df.empty:
        st.markdown(
            render_empty_state(
                "🧾",
                "No expenses recorded yet",
                "Add an expense manually, upload a CSV file, or load the fictional demo dataset from CSV & Data Management.",
            ),
            unsafe_allow_html=True,
        )
    else:
        min_d = date.fromisoformat(str(all_exp_df["date"].min()))
        max_d = date.fromisoformat(str(all_exp_df["date"].max()))

        f1, f2, f3, f4 = st.columns([1.4, 1.2, 0.9, 0.9])
        with f1:
            search_q = st.text_input(
                "Search description or category",
                placeholder="Search e.g. rent, groceries, wifi...",
                key="exp_search",
            )
        with f2:
            sel_cats = st.multiselect(
                "Category",
                options=list(EXPENSE_CATEGORIES),
                default=[],
                key="exp_cat_filter",
            )
        with f3:
            start_d = st.date_input("From", value=min_d, key="exp_start_filter")
        with f4:
            end_d = st.date_input("To", value=max_d, key="exp_end_filter")

        if start_d > end_d:
            st.error("From date cannot be after To date.")
            filtered_df = all_exp_df.iloc[0:0]
        else:
            filtered_df = get_transactions_df(
                tx_type="expense",
                start_date=start_d.isoformat(),
                end_date=end_d.isoformat(),
                categories=sel_cats or None,
                search_text=search_q,
            )

        exp_sum = calculate_summary(filtered_df)
        top_cat = get_highest_spending_category(filtered_df)

        k1, k2, k3 = st.columns(3)
        with k1:
            st.markdown(
                render_kpi_card(
                    "Filtered Spending",
                    format_inr(exp_sum["total_expenses"]),
                    f"{exp_sum['expense_count']} expense(s)",
                    accent="navy",
                ),
                unsafe_allow_html=True,
            )
        with k2:
            avg_exp = (
                exp_sum["total_expenses"] / exp_sum["expense_count"]
                if exp_sum["expense_count"] > 0
                else 0.0
            )
            st.markdown(
                render_kpi_card(
                    "Average Expense",
                    format_inr(avg_exp),
                    "Per matching transaction",
                    accent="blue",
                ),
                unsafe_allow_html=True,
            )
        with k3:
            st.markdown(
                render_kpi_card(
                    "Highest Category",
                    top_cat["category"] if top_cat else "—",
                    f"{format_inr(top_cat['amount'])} ({top_cat['share_pct']:.1f}%)" if top_cat else "No expenses",
                    accent="red" if top_cat else "blue",
                ),
                unsafe_allow_html=True,
            )

        st.write("")
        if filtered_df.empty:
            st.info("No expenses matched your filters.")
        else:
            # Show up to 500 rows for snappy rendering while calculations cover 100% of records
            total_matched = len(filtered_df)
            show_df = filtered_df.head(500)[["id", "date", "category", "amount", "description"]].copy()
            show_df["amount"] = show_df["amount"].apply(format_inr)
            show_df = show_df.rename(
                columns={
                    "id": "Transaction ID",
                    "date": "Date",
                    "category": "Category",
                    "amount": "Amount",
                    "description": "Description",
                }
            )
            if total_matched > 500:
                st.caption(f"Showing the most recent 500 of {total_matched:,} matching records. Totals above include all {total_matched:,} records.")
            st.dataframe(show_df, width="stretch", hide_index=True)

            st.markdown("#### Edit or Delete Expense")
            selectable = filtered_df.head(300)
            options = {
                int(r["id"]): f"#{int(r['id'])} | {r['date']} | {r['category']} | {format_inr(r['amount'])} | {r['description'][:40]}"
                for _, r in selectable.iterrows()
            }
            chosen_id = st.selectbox(
                "Select Expense",
                options=list(options.keys()),
                format_func=lambda x: options[x],
                key="exp_edit_select",
            )
            row = selectable.loc[selectable["id"] == chosen_id].iloc[0]

            with st.form(f"edit_expense_form_{chosen_id}"):
                e1, e2, e3 = st.columns(3)
                with e1:
                    new_date = st.date_input("Date", value=date.fromisoformat(str(row["date"])))
                with e2:
                    c_idx = (
                        list(EXPENSE_CATEGORIES).index(row["category"])
                        if row["category"] in EXPENSE_CATEGORIES
                        else 0
                    )
                    new_cat = st.selectbox("Category", options=list(EXPENSE_CATEGORIES), index=c_idx)
                with e3:
                    new_amt = st.number_input(
                        "Amount (Rs.)",
                        min_value=0.0,
                        value=float(row["amount"]),
                        step=50.0,
                        format="%.2f",
                    )
                new_desc = st.text_input("Description", value=str(row["description"]), max_chars=250)
                if st.form_submit_button("✏️ Update Expense", type="primary"):
                    if new_amt <= 0:
                        st.error("Amount must be greater than Rs. 0.00.")
                    else:
                        try:
                            update_transaction(
                                tx_id=int(chosen_id),
                                tx_date=new_date,
                                tx_type="expense",
                                category=new_cat,
                                amount=new_amt,
                                description=new_desc,
                            )
                            st.session_state["expense_flash"] = (
                                "success",
                                f"Expense #{chosen_id} updated successfully.",
                            )
                            st.rerun()
                        except Exception as exc:
                            st.error(f"Update failed: {exc}")

            del_key = "exp_confirm_delete_id"
            if st.session_state.get(del_key) == chosen_id:
                st.warning(
                    f"Confirm deletion of Expense **#{chosen_id}** "
                    f"({row['category']} — {format_inr(row['amount'])})?"
                )
                dc1, dc2, _ = st.columns([1, 1, 3])
                with dc1:
                    if st.button("✅ Confirm Delete", key=f"exp_del_yes_{chosen_id}", type="primary"):
                        delete_transaction(int(chosen_id))
                        st.session_state.pop(del_key, None)
                        st.session_state["expense_flash"] = (
                            "success",
                            f"Expense #{chosen_id} deleted.",
                        )
                        st.rerun()
                with dc2:
                    if st.button("Cancel", key=f"exp_del_no_{chosen_id}"):
                        st.session_state.pop(del_key, None)
                        st.rerun()
            else:
                if st.button("🗑️ Delete Selected Expense", key=f"exp_del_req_{chosen_id}"):
                    st.session_state[del_key] = chosen_id
                    st.rerun()

with tab_csv:
    st.subheader("Quick Expense CSV Upload")
    st.caption(
        "Upload a CSV containing `date, category, amount, description` (and optional `type`). "
        "Invalid rows and duplicates are flagged clearly and never imported silently."
    )
    sample_exp_csv = (
        "date,type,category,amount,description\n"
        "2026-12-10,expense,Food,1250,Supermarket groceries\n"
        "2026-12-11,expense,Transportation,450,Metro recharge\n"
    )
    st.download_button(
        "⬇️ Download Expense CSV Template",
        data=sample_exp_csv.encode("utf-8"),
        file_name="expense_template.csv",
        mime="text/csv",
    )
    exp_file = st.file_uploader("Select expense CSV file", type=["csv"], key="exp_csv_uploader")
    if exp_file is not None:
        try:
            raw_df = parse_csv_bytes(exp_file.getvalue())
            fps = get_existing_fingerprints()
            result = validate_csv_dataframe(raw_df, existing_fingerprints=fps, default_type="expense")
            if result["missing_columns"]:
                st.error(
                    "Missing required CSV column(s): **"
                    + ", ".join(result["missing_columns"])
                    + "**. No rows were imported."
                )
            else:
                m1, m2, m3 = st.columns(3)
                m1.metric("Valid (Ready)", len(result["valid_rows"]))
                m2.metric("Duplicates (Skipped)", len(result["duplicate_rows"]))
                m3.metric("Invalid (Blocked)", len(result["invalid_rows"]))

                if not result["preview_df"].empty:
                    st.dataframe(result["preview_df"], width="stretch", hide_index=True)

                if result["invalid_rows"]:
                    st.warning(
                        f"{len(result['invalid_rows'])} invalid row(s) detected. "
                        "Use the full CSV & Data Management page to edit and correct invalid rows inline."
                    )

                if result["valid_rows"]:
                    if st.button(
                        f"✅ Import {len(result['valid_rows'])} Valid Expense(s)",
                        type="primary",
                        key="exp_csv_import_btn",
                    ):
                        stats = bulk_insert_transactions(result["valid_rows"], skip_duplicates=True)
                        st.session_state["expense_flash"] = (
                            "success",
                            f"Imported {stats['inserted']} expense(s). Skipped {stats['skipped_duplicates']} duplicate(s).",
                        )
                        st.rerun()
        except ValueError as exc:
            st.error(str(exc))

with tab_summary:
    all_exp_df = get_transactions_df(tx_type="expense")
    if all_exp_df.empty:
        st.info("Add expenses to see category-wise summaries and monthly trends.")
    else:
        cat_df = calculate_category_breakdown(all_exp_df, tx_type="expense")
        trends_df = calculate_monthly_trends(all_exp_df)

        s1, s2 = st.columns(2)
        with s1:
            fig_bar = px.bar(
                cat_df,
                x="category",
                y="amount",
                color="category",
                color_discrete_sequence=CHART_PALETTE,
                text="share_pct",
            )
            fig_bar.update_traces(
                texttemplate="%{text:.1f}%",
                textposition="outside",
                hovertemplate="<b>%{x}</b><br>Rs. %{y:,.2f}<extra></extra>",
            )
            fig_bar.update_layout(showlegend=False, yaxis_tickprefix="Rs. ", yaxis_tickformat=",.0f")
            style_plotly_fig(fig_bar, height=340, title="Category-Wise Spending")
            st.plotly_chart(fig_bar, width="stretch")

        with s2:
            fig_trend = go.Figure()
            fig_trend.add_trace(
                go.Scatter(
                    x=trends_df["month_label"],
                    y=trends_df["expenses"],
                    mode="lines+markers",
                    name="Monthly Expenses",
                    line=dict(color=THEME_COLORS["red"], width=3),
                    marker=dict(size=8),
                    hovertemplate="<b>%{x}</b><br>Expenses: Rs. %{y:,.2f}<extra></extra>",
                )
            )
            fig_trend.update_layout(yaxis_tickprefix="Rs. ", yaxis_tickformat=",.0f")
            style_plotly_fig(fig_trend, height=340, title="Monthly Expense Trend")
            st.plotly_chart(fig_trend, width="stretch")

        st.markdown("#### Numeric Category Breakdown")
        tbl = cat_df.copy()
        tbl["Amount"] = tbl["amount"].apply(format_inr)
        tbl["Share"] = tbl["share_pct"].apply(lambda v: f"{v:.1f}%")
        tbl = tbl.rename(columns={"category": "Category", "count": "Transactions"})[
            ["Category", "Transactions", "Amount", "Share"]
        ]
        st.dataframe(tbl, width="stretch", hide_index=True)

st.markdown(
    f'<div class="fw-disclaimer">ℹ️ {escape_html(EDUCATIONAL_DISCLAIMER)}</div>',
    unsafe_allow_html=True,
)
