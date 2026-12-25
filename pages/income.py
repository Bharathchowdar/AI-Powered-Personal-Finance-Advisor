"""Module 2: Income Management."""

from __future__ import annotations

from datetime import date

import streamlit as st

from database import add_transaction, delete_transaction, get_transactions_df, update_transaction
from finance_engine import calculate_category_breakdown, calculate_summary
from utils import (
    EDUCATIONAL_DISCLAIMER,
    INCOME_SOURCES,
    escape_html,
    format_inr,
    render_empty_state,
    render_hero,
    render_kpi_card,
)

st.markdown(
    render_hero(
        "Income Management",
        "Record, update, filter, and review all your income sources in local SQLite storage.",
        badge_text="Module 2 • CRUD Enabled",
    ),
    unsafe_allow_html=True,
)

# Flash message helper
if "income_flash" in st.session_state:
    kind, msg = st.session_state.pop("income_flash")
    getattr(st, kind)(msg)

# Tabs for clean organization
tab_add, tab_history = st.tabs(["➕ Add Income", "📋 Income History & Manage"])

with tab_add:
    with st.form("add_income_form", clear_on_submit=True):
        st.subheader("Add New Income Record")
        c1, c2, c3 = st.columns(3)
        with c1:
            inc_date = st.date_input("Date *", value=date.today(), max_value=date.today())
        with c2:
            inc_source = st.selectbox("Source *", options=list(INCOME_SOURCES))
        with c3:
            inc_amount = st.number_input(
                "Amount (Rs.) *",
                min_value=0.0,
                value=0.0,
                step=500.0,
                format="%.2f",
            )
        inc_desc = st.text_input(
            "Description",
            placeholder="e.g., Monthly salary credit, freelance invoice #102",
            max_chars=250,
        )
        submitted = st.form_submit_button("💾 Save Income", type="primary")
        if submitted:
            if inc_amount <= 0:
                st.error("Please enter an income amount greater than Rs. 0.00.")
            else:
                try:
                    new_id = add_transaction(
                        tx_date=inc_date,
                        tx_type="income",
                        category=inc_source,
                        amount=inc_amount,
                        description=inc_desc,
                    )
                    st.session_state["income_flash"] = (
                        "success",
                        f"Income #{new_id} ({inc_source} — {format_inr(inc_amount)}) saved successfully.",
                    )
                    st.rerun()
                except Exception as exc:
                    st.error(f"Could not save income: {exc}")

with tab_history:
    all_inc_df = get_transactions_df(tx_type="income")

    if all_inc_df.empty:
        st.markdown(
            render_empty_state(
                "💰",
                "No income records yet",
                "Switch to the 'Add Income' tab above or import transactions via CSV & Data Management.",
            ),
            unsafe_allow_html=True,
        )
    else:
        min_d = date.fromisoformat(str(all_inc_df["date"].min()))
        max_d = date.fromisoformat(str(all_inc_df["date"].max()))

        f1, f2, f3 = st.columns([1.1, 1.1, 1.4])
        with f1:
            start_d = st.date_input("From Date", value=min_d, key="inc_start_filter")
        with f2:
            end_d = st.date_input("To Date", value=max_d, key="inc_end_filter")
        with f3:
            selected_sources = st.multiselect(
                "Filter by Source",
                options=list(INCOME_SOURCES),
                default=[],
                key="inc_source_filter",
            )

        if start_d > end_d:
            st.error("Start date cannot be later than end date.")
            filtered_df = all_inc_df.iloc[0:0]
        else:
            filtered_df = get_transactions_df(
                tx_type="income",
                start_date=start_d.isoformat(),
                end_date=end_d.isoformat(),
                categories=selected_sources or None,
            )

        inc_summary = calculate_summary(filtered_df)
        inc_cats = calculate_category_breakdown(filtered_df, tx_type="income")
        top_src = inc_cats.iloc[0]["category"] if not inc_cats.empty else "—"
        top_src_amt = format_inr(inc_cats.iloc[0]["amount"]) if not inc_cats.empty else "Rs. 0.00"

        k1, k2, k3 = st.columns(3)
        with k1:
            st.markdown(
                render_kpi_card(
                    "Filtered Total Income",
                    format_inr(inc_summary["total_income"]),
                    f"{inc_summary['income_count']} record(s) matched",
                    accent="green",
                ),
                unsafe_allow_html=True,
            )
        with k2:
            avg_inc = (
                inc_summary["total_income"] / inc_summary["income_count"]
                if inc_summary["income_count"] > 0
                else 0.0
            )
            st.markdown(
                render_kpi_card(
                    "Average Entry",
                    format_inr(avg_inc),
                    "Per filtered income entry",
                    accent="blue",
                ),
                unsafe_allow_html=True,
            )
        with k3:
            st.markdown(
                render_kpi_card(
                    "Top Income Source",
                    str(top_src),
                    top_src_amt,
                    accent="navy",
                ),
                unsafe_allow_html=True,
            )

        st.write("")
        if filtered_df.empty:
            st.info("No income records match the selected filters.")
        else:
            display_df = filtered_df[["id", "date", "category", "amount", "description"]].copy()
            display_df["amount"] = display_df["amount"].apply(format_inr)
            display_df = display_df.rename(
                columns={
                    "id": "Income ID",
                    "date": "Date",
                    "category": "Source",
                    "amount": "Amount",
                    "description": "Description",
                }
            )
            st.dataframe(display_df, width="stretch", hide_index=True)

            st.markdown("#### Edit or Delete Income Record")
            options = {
                int(r["id"]): f"#{int(r['id'])} | {r['date']} | {r['category']} | {format_inr(r['amount'])} | {r['description'][:40]}"
                for _, r in filtered_df.iterrows()
            }
            chosen_id = st.selectbox(
                "Select Income Entry",
                options=list(options.keys()),
                format_func=lambda x: options[x],
                key="inc_edit_select",
            )
            row = filtered_df.loc[filtered_df["id"] == chosen_id].iloc[0]

            with st.form(f"edit_income_form_{chosen_id}"):
                e1, e2, e3 = st.columns(3)
                with e1:
                    new_date = st.date_input("Date", value=date.fromisoformat(str(row["date"])))
                with e2:
                    src_idx = list(INCOME_SOURCES).index(row["category"]) if row["category"] in INCOME_SOURCES else 0
                    new_source = st.selectbox("Source", options=list(INCOME_SOURCES), index=src_idx)
                with e3:
                    new_amt = st.number_input(
                        "Amount (Rs.)",
                        min_value=0.0,
                        value=float(row["amount"]),
                        step=100.0,
                        format="%.2f",
                    )
                new_desc = st.text_input("Description", value=str(row["description"]), max_chars=250)
                upd_btn = st.form_submit_button("✏️ Update Income", type="primary")
                if upd_btn:
                    if new_amt <= 0:
                        st.error("Amount must be greater than Rs. 0.00.")
                    else:
                        try:
                            update_transaction(
                                tx_id=int(chosen_id),
                                tx_date=new_date,
                                tx_type="income",
                                category=new_source,
                                amount=new_amt,
                                description=new_desc,
                            )
                            st.session_state["income_flash"] = (
                                "success",
                                f"Income #{chosen_id} updated successfully.",
                            )
                            st.rerun()
                        except Exception as exc:
                            st.error(f"Update failed: {exc}")

            # Two-step delete confirmation
            del_key = "inc_confirm_delete_id"
            if st.session_state.get(del_key) == chosen_id:
                st.warning(
                    f"Are you sure you want to permanently delete Income **#{chosen_id}** "
                    f"({row['category']} — {format_inr(row['amount'])})?"
                )
                dc1, dc2, _ = st.columns([1, 1, 3])
                with dc1:
                    if st.button("✅ Confirm Delete", key=f"inc_del_yes_{chosen_id}", type="primary"):
                        delete_transaction(int(chosen_id))
                        st.session_state.pop(del_key, None)
                        st.session_state["income_flash"] = (
                            "success",
                            f"Income #{chosen_id} deleted.",
                        )
                        st.rerun()
                with dc2:
                    if st.button("Cancel", key=f"inc_del_no_{chosen_id}"):
                        st.session_state.pop(del_key, None)
                        st.rerun()
            else:
                if st.button("🗑️ Delete Selected Income", key=f"inc_del_req_{chosen_id}"):
                    st.session_state[del_key] = chosen_id
                    st.rerun()

st.markdown(
    f'<div class="fw-disclaimer">ℹ️ {escape_html(EDUCATIONAL_DISCLAIMER)}</div>',
    unsafe_allow_html=True,
)
