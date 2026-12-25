"""Module 8 & 9: CSV Import/Export, Demo Data Loader, Backup & Local Data Management."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from database import (
    bulk_insert_transactions,
    delete_all_transactions,
    export_db_bytes,
    get_db_stats,
    get_existing_fingerprints,
    get_savings_goals_df,
    get_transactions_df,
    reset_all_data,
)
from finance_engine import (
    build_sample_csv_template,
    dataframe_to_csv_bytes,
    parse_csv_bytes,
    validate_csv_dataframe,
)
from utils import (
    EDUCATIONAL_DISCLAIMER,
    EXPENSE_CATEGORIES,
    INCOME_SOURCES,
    SAMPLE_CSV_PATH,
    escape_html,
    render_hero,
    render_kpi_card,
)

st.markdown(
    render_hero(
        "CSV & Data Management",
        "Import validated CSV files with duplicate protection, correct invalid rows, export backups, or load fictional demo data.",
        badge_text="Modules 8 & 9 • Safe Local Storage",
    ),
    unsafe_allow_html=True,
)

if "data_flash" in st.session_state:
    kind, msg = st.session_state.pop("data_flash")
    getattr(st, kind)(msg)

stats = get_db_stats()
k1, k2, k3, k4 = st.columns(4)
with k1:
    st.markdown(render_kpi_card("Saved Transactions", f"{stats['transactions']:,}", "SQLite Transactions table", accent="blue"), unsafe_allow_html=True)
with k2:
    st.markdown(render_kpi_card("Saved Budgets", f"{stats['budgets']:,}", "Monthly category limits", accent="navy"), unsafe_allow_html=True)
with k3:
    st.markdown(render_kpi_card("Savings Goals", f"{stats['savings_goals']:,}", "Explicitly tracked targets", accent="green"), unsafe_allow_html=True)
with k4:
    st.markdown(render_kpi_card("Contributions Logged", f"{stats['savings_contributions']:,}", "Audit history entries", accent="green"), unsafe_allow_html=True)

st.write("")

tab_import, tab_export, tab_sample, tab_danger = st.tabs(
    ["📥 Import CSV", "📤 Export & Backup", "🧪 Sample Demo Data", "🗑️ Reset Local Data"]
)

with tab_import:
    st.subheader("Import Transactions from CSV")
    st.markdown(
        f"Required columns: **`date, type, category, amount, description`** &nbsp;|&nbsp; "
        f"Types: `income`, `expense` &nbsp;|&nbsp; "
        f"Income sources: {', '.join(INCOME_SOURCES)} &nbsp;|&nbsp; "
        f"Expense categories: {', '.join(EXPENSE_CATEGORIES)}"
    )

    st.download_button(
        "⬇️ Download Sample CSV Template",
        data=build_sample_csv_template().encode("utf-8"),
        file_name="finwise_csv_template.csv",
        mime="text/csv",
    )

    uploaded = st.file_uploader("Choose a CSV file to validate and preview", type=["csv"], key="dm_csv_upload")
    if uploaded is not None:
        try:
            raw_df = parse_csv_bytes(uploaded.getvalue())
            existing_fps = get_existing_fingerprints()
            val_res = validate_csv_dataframe(raw_df, existing_fingerprints=existing_fps)

            if val_res["missing_columns"]:
                st.error(
                    "❌ **Missing Required Column(s):** "
                    + ", ".join(f"`{c}`" for c in val_res["missing_columns"])
                    + ". No rows were imported. Please fix the header row and upload again."
                )
            else:
                v_cnt = len(val_res["valid_rows"])
                d_cnt = len(val_res["duplicate_rows"])
                i_cnt = len(val_res["invalid_rows"])

                m1, m2, m3 = st.columns(3)
                m1.metric("✅ Valid Rows (Ready)", v_cnt)
                m2.metric("🔁 Duplicate Rows (Skipped)", d_cnt)
                m3.metric("❌ Invalid Rows (Blocked)", i_cnt)

                if not val_res["preview_df"].empty:
                    st.markdown("#### Full Validation Preview")
                    st.dataframe(val_res["preview_df"], width="stretch", hide_index=True)

                if d_cnt > 0:
                    st.info(
                        f"Detected **{d_cnt}** duplicate row(s) (matching existing database records or earlier rows in this CSV). "
                        "Duplicates will be skipped automatically to prevent repeated-upload errors."
                    )

                # Inline correction editor for invalid rows
                if i_cnt > 0:
                    st.warning(
                        f"Found **{i_cnt}** invalid row(s). Invalid rows are **never** imported silently. "
                        "Correct them in the table below and click **Re-validate & Import Corrected Rows**."
                    )
                    err_df = pd.DataFrame(val_res["invalid_rows"])[
                        ["row_number", "date", "type", "category", "amount", "description", "error"]
                    ]
                    edited_err_df = st.data_editor(
                        err_df,
                        width="stretch",
                        hide_index=True,
                        disabled=["row_number", "error"],
                        key="dm_invalid_editor",
                    )
                    if st.button("🔄 Re-validate & Import Corrected Rows", key="dm_import_fixed_btn"):
                        fixed_input = edited_err_df[["date", "type", "category", "amount", "description"]]
                        recheck = validate_csv_dataframe(fixed_input, existing_fingerprints=get_existing_fingerprints())
                        if recheck["valid_rows"]:
                            ins_stats = bulk_insert_transactions(recheck["valid_rows"], skip_duplicates=True)
                            still_bad = len(recheck["invalid_rows"])
                            if still_bad > 0:
                                st.warning(
                                    f"Imported {ins_stats['inserted']} corrected row(s) "
                                    f"(skipped {ins_stats['skipped_duplicates']} duplicate(s)). "
                                    f"{still_bad} row(s) are still invalid — please check values and retry."
                                )
                            else:
                                st.session_state["data_flash"] = (
                                    "success",
                                    f"All corrected rows validated! Imported {ins_stats['inserted']} row(s), "
                                    f"skipped {ins_stats['skipped_duplicates']} duplicate(s).",
                                )
                                st.rerun()
                        else:
                            st.error("No valid rows found after edits. Please fix dates, types, categories, and positive amounts.")

                # Import the originally valid rows
                if v_cnt > 0:
                    if st.button(
                        f"✅ Import {v_cnt} Valid Transaction(s)",
                        type="primary",
                        key="dm_import_valid_btn",
                    ):
                        ins_stats = bulk_insert_transactions(val_res["valid_rows"], skip_duplicates=True)
                        st.session_state["data_flash"] = (
                            "success",
                            f"Imported {ins_stats['inserted']} transaction(s). "
                            f"Skipped {ins_stats['skipped_duplicates']} duplicate(s).",
                        )
                        st.rerun()
                elif i_cnt == 0 and d_cnt > 0:
                    st.success("All rows in this file are already saved in your database — zero duplicates added.")
        except ValueError as exc:
            st.error(f"CSV Validation Error: {exc}")

with tab_export:
    st.subheader("Export Transactions & Local Database Backup")
    tx_df = get_transactions_df()
    goals_df = get_savings_goals_df()

    c1, c2, c3 = st.columns(3)
    with c1:
        st.markdown("**All Transactions (CSV)**")
        st.caption(f"{len(tx_df):,} transaction row(s)")
        st.download_button(
            "⬇️ Export Transactions CSV",
            data=dataframe_to_csv_bytes(tx_df, ["id", "date", "type", "category", "amount", "description"])
            if not tx_df.empty
            else b"id,date,type,category,amount,description\n",
            file_name="finwise_transactions_export.csv",
            mime="text/csv",
            width="stretch",
        )
    with c2:
        st.markdown("**Savings Goals (CSV)**")
        st.caption(f"{len(goals_df):,} savings goal(s)")
        st.download_button(
            "⬇️ Export Savings Goals CSV",
            data=dataframe_to_csv_bytes(goals_df, ["id", "title", "target_amount", "saved_amount", "target_date", "notes"])
            if not goals_df.empty
            else b"id,title,target_amount,saved_amount,target_date,notes\n",
            file_name="finwise_savings_goals_export.csv",
            mime="text/csv",
            width="stretch",
        )
    with c3:
        st.markdown("**Full SQLite Backup (.db)**")
        st.caption("Complete local database snapshot")
        st.download_button(
            "💾 Download SQLite Backup",
            data=export_db_bytes(),
            file_name="finwise_backup.db",
            mime="application/octet-stream",
            width="stretch",
        )

    st.info(
        "💡 **Backup Recommendation:** Keep periodic exports of your CSV or `.db` backup file in a safe local folder. "
        "FinWise AI never uploads your financial data to any cloud server."
    )

with tab_sample:
    st.subheader("Load Fictional Demo Dataset")
    st.caption(
        "The application always starts with an empty database. Use this explicit button if you want "
        "to explore FinWise AI with realistic **fictional** multi-month records (Jul–Dec 2026). "
        "Repeated clicks will NOT create duplicate records."
    )
    if SAMPLE_CSV_PATH.exists():
        sample_bytes = SAMPLE_CSV_PATH.read_bytes()
        sample_df = parse_csv_bytes(sample_bytes)
        st.dataframe(sample_df.head(12), width="stretch", hide_index=True)
        st.caption(f"Previewing first 12 of {len(sample_df)} fictional rows from `sample_data/sample_transactions.csv`.")

        col_s1, col_s2, _ = st.columns([1.4, 1.4, 2])
        with col_s1:
            if st.button("🚀 Load Fictional Sample Data", type="primary", width="stretch"):
                res = validate_csv_dataframe(sample_df, existing_fingerprints=get_existing_fingerprints())
                ins = bulk_insert_transactions(res["valid_rows"], skip_duplicates=True)
                st.session_state["data_flash"] = (
                    "success",
                    f"Loaded {ins['inserted']} fictional sample transaction(s). "
                    f"Skipped {ins['skipped_duplicates'] + len(res['duplicate_rows'])} duplicate(s).",
                )
                st.rerun()
        with col_s2:
            st.download_button(
                "⬇️ Download Sample CSV",
                data=sample_bytes,
                file_name="sample_transactions.csv",
                mime="text/csv",
                width="stretch",
            )
    else:
        st.error(f"Sample file not found at `{SAMPLE_CSV_PATH}`.")

with tab_danger:
    st.subheader("Delete Local Data")
    st.warning("Deletions permanently remove records from your local SQLite database. Export a backup first if needed.")

    # Option 1: Clear transactions only
    st.markdown("#### 1. Delete All Transactions Only")
    tx_chk = st.checkbox("I understand this will permanently delete all transactions.", key="dm_chk_tx")
    if st.button("🗑️ Clear All Transactions", disabled=not tx_chk, key="dm_btn_clear_tx"):
        count = delete_all_transactions()
        st.session_state["data_flash"] = ("success", f"Deleted {count:,} transaction(s) from local storage.")
        st.rerun()

    st.divider()

    # Option 2: Reset entire database
    st.markdown("#### 2. Reset Entire Local Database")
    all_chk = st.checkbox(
        "I understand this will permanently delete ALL transactions, budgets, savings goals, and contribution logs.",
        key="dm_chk_all",
    )
    if st.button("🔥 Reset Everything to Empty State", disabled=not all_chk, key="dm_btn_reset_all"):
        reset_all_data()
        st.session_state["data_flash"] = ("success", "Local database has been reset to a clean empty state.")
        st.rerun()

st.markdown(
    f'<div class="fw-disclaimer">🔒 Local-only storage. No banking passwords, card numbers, or credentials are stored. '
    f'{escape_html(EDUCATIONAL_DISCLAIMER)}</div>',
    unsafe_allow_html=True,
)
