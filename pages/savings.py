"""Module 6: Savings Goal Tracker."""

from __future__ import annotations

from datetime import date, timedelta

import streamlit as st

from database import (
    add_savings_goal,
    delete_savings_goal,
    get_savings_contributions_df,
    get_savings_goals_df,
    record_savings_contribution,
    update_savings_goal,
)
from finance_engine import calculate_overall_savings_summary, calculate_savings_goal_progress
from utils import (
    EDUCATIONAL_DISCLAIMER,
    THEME_COLORS,
    escape_html,
    format_inr,
    format_pct,
    render_empty_state,
    render_hero,
    render_kpi_card,
    render_progress_bar,
)

st.markdown(
    render_hero(
        "Savings Goal Tracker",
        "Set clear targets and track explicitly recorded savings contributions — never inferred from unspent income.",
        badge_text="Module 6 • Explicit Contributions",
    ),
    unsafe_allow_html=True,
)

if "savings_flash" in st.session_state:
    kind, msg = st.session_state.pop("savings_flash")
    getattr(st, kind)(msg)

goals_df = get_savings_goals_df()
overall = calculate_overall_savings_summary(goals_df)

# Top KPI Row
k1, k2, k3, k4 = st.columns(4)
with k1:
    st.markdown(
        render_kpi_card(
            "Total Recorded Savings",
            format_inr(overall["total_saved"]),
            "Explicitly contributed",
            accent="green",
            sub_class="pos" if overall["total_saved"] > 0 else "",
        ),
        unsafe_allow_html=True,
    )
with k2:
    st.markdown(
        render_kpi_card(
            "Combined Goal Target",
            format_inr(overall["total_target"]),
            f"{overall['goal_count']} active goal(s)",
            accent="navy",
        ),
        unsafe_allow_html=True,
    )
with k3:
    st.markdown(
        render_kpi_card(
            "Remaining to Save",
            format_inr(overall["total_remaining"]),
            f"{overall['completed_count']} completed",
            accent="blue",
        ),
        unsafe_allow_html=True,
    )
with k4:
    st.markdown(
        render_kpi_card(
            "Overall Progress",
            format_pct(overall["overall_progress_pct"], not_set_label="No goals yet"),
            "Recorded / Target × 100",
            accent="green" if (overall["overall_progress_pct"] or 0) >= 50 else "amber",
        ),
        unsafe_allow_html=True,
    )

st.write("")

tab_goals, tab_add, tab_manage, tab_log = st.tabs(
    ["🎯 Goal Progress", "➕ Create Goal", "✏️ Edit / Contribute / Delete", "📜 Contribution Log"]
)

with tab_goals:
    if goals_df.empty:
        st.markdown(
            render_empty_state(
                "🏦",
                "No savings goals yet",
                "Create a goal such as 'Buy Laptop' or 'Emergency Fund' in the Create Goal tab to start recording explicit savings.",
            ),
            unsafe_allow_html=True,
        )
    else:
        c_left, c_right = st.columns(2)
        for idx, g in goals_df.iterrows():
            prog = calculate_savings_goal_progress(
                g["saved_amount"], g["target_amount"], str(g["target_date"])
            )
            pct = prog["progress_pct"] or 0.0
            bar_color = THEME_COLORS["green"] if prog["is_completed"] else THEME_COLORS["blue"]
            badge_cls = "fw-badge-green" if prog["is_completed"] else "fw-badge-blue"
            badge_text = "Completed 🎉" if prog["is_completed"] else f"{pct:.1f}% Complete"

            pace_line = ""
            if not prog["is_completed"] and prog["suggested_monthly_save"] is not None:
                pace_line = (
                    f"Target pace: ~{format_inr(prog['suggested_monthly_save'])}/month "
                    f"({prog['months_left']} month(s) left)"
                )
            elif not prog["is_completed"] and prog["months_left"] == 0:
                pace_line = "Target date reached or passed — consider revising timeline."

            notes_html = (
                f'<div class="fw-item-note">{escape_html(g["notes"])}</div>'
                if g["notes"]
                else ""
            )

            pace_html = (
                f'<div class="fw-item-pace">{escape_html(pace_line)}</div>'
                if pace_line
                else ""
            )

            card = (
                f'<div class="fw-card" style="padding:1.25rem 1.4rem;">'
                f'<div style="display:flex;justify-content:space-between;align-items:center;gap:0.5rem;">'
                f'<strong class="fw-item-title">{escape_html(g["title"])}</strong>'
                f'<span class="fw-badge {badge_cls}">{escape_html(badge_text)}</span>'
                f"</div>"
                f'<div class="fw-item-meta">'
                f'Recorded: <strong class="fw-text-pos">{format_inr(g["saved_amount"])}</strong> '
                f'&nbsp;/&nbsp; Target: <strong>{format_inr(g["target_amount"])}</strong>'
                f"</div>"
                f"{render_progress_bar(prog['capped_pct'], bar_color)}"
                f'<div class="fw-item-foot" style="display:flex;justify-content:space-between;flex-wrap:wrap;gap:0.35rem;">'
                f'<span>Remaining: <strong>{format_inr(prog["remaining"])}</strong></span>'
                f'<span>Target Date: <strong>{escape_html(g["target_date"])}</strong></span>'
                f"</div>"
                f"{pace_html}"
                f"{notes_html}"
                f"</div>"
            )
            with (c_left if idx % 2 == 0 else c_right):
                st.markdown(card, unsafe_allow_html=True)

with tab_add:
    with st.form("create_goal_form", clear_on_submit=True):
        st.subheader("Create New Savings Goal")
        c1, c2 = st.columns(2)
        with c1:
            g_title = st.text_input("Goal Name *", placeholder="e.g., Buy Laptop", max_chars=100)
            g_target = st.number_input("Target Amount (Rs.) *", min_value=0.0, value=0.0, step=1000.0, format="%.2f")
        with c2:
            g_saved = st.number_input(
                "Initial Recorded Savings (Rs.)",
                min_value=0.0,
                value=0.0,
                step=500.0,
                format="%.2f",
                help="Enter only money already explicitly set aside for this goal.",
            )
            g_date = st.date_input("Target Date *", value=date.today() + timedelta(days=365))
        g_notes = st.text_input("Notes (optional)", placeholder="Purpose or milestone notes", max_chars=250)

        if st.form_submit_button("💾 Create Goal", type="primary"):
            if not g_title.strip():
                st.error("Goal name is required.")
            elif g_target <= 0:
                st.error("Target amount must be greater than Rs. 0.00.")
            else:
                try:
                    new_id = add_savings_goal(
                        title=g_title,
                        target_amount=g_target,
                        saved_amount=g_saved,
                        target_date=g_date,
                        notes=g_notes,
                    )
                    st.session_state["savings_flash"] = (
                        "success",
                        f"Savings goal '{g_title.strip()}' (#{new_id}) created!",
                    )
                    st.rerun()
                except Exception as exc:
                    st.error(f"Could not create goal: {exc}")

with tab_manage:
    if goals_df.empty:
        st.info("Create a savings goal first before adding contributions or editing.")
    else:
        options = {
            int(r["id"]): f"#{int(r['id'])} — {r['title']} ({format_inr(r['saved_amount'])} / {format_inr(r['target_amount'])})"
            for _, r in goals_df.iterrows()
        }
        chosen_id = st.selectbox(
            "Select Savings Goal",
            options=list(options.keys()),
            format_func=lambda x: options[x],
            key="sav_manage_select",
        )
        goal = goals_df.loc[goals_df["id"] == chosen_id].iloc[0]

        st.markdown("#### 💵 Record Explicit Contribution")
        with st.form(f"contrib_form_{chosen_id}", clear_on_submit=True):
            cc1, cc2, cc3 = st.columns([1, 1, 1.5])
            with cc1:
                c_date = st.date_input("Contribution Date", value=date.today(), max_value=date.today())
            with cc2:
                c_amt = st.number_input("Amount Added (Rs.) *", min_value=0.0, value=0.0, step=500.0, format="%.2f")
            with cc3:
                c_note = st.text_input("Note", placeholder="e.g., Monthly transfer to goal jar", max_chars=200)
            if st.form_submit_button("➕ Record Contribution", type="primary"):
                if c_amt <= 0:
                    st.error("Contribution amount must be greater than Rs. 0.00.")
                else:
                    try:
                        record_savings_contribution(int(chosen_id), c_date, c_amt, c_note)
                        st.session_state["savings_flash"] = (
                            "success",
                            f"Recorded {format_inr(c_amt)} toward '{goal['title']}'.",
                        )
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Could not record contribution: {exc}")

        st.markdown("#### ✏️ Edit Goal Details")
        with st.form(f"edit_goal_form_{chosen_id}"):
            ec1, ec2 = st.columns(2)
            with ec1:
                e_title = st.text_input("Goal Name", value=str(goal["title"]), max_chars=100)
                e_target = st.number_input(
                    "Target Amount (Rs.)",
                    min_value=0.0,
                    value=float(goal["target_amount"]),
                    step=1000.0,
                    format="%.2f",
                )
            with ec2:
                e_saved = st.number_input(
                    "Recorded Savings (Rs.)",
                    min_value=0.0,
                    value=float(goal["saved_amount"]),
                    step=500.0,
                    format="%.2f",
                )
                e_date = st.date_input("Target Date", value=date.fromisoformat(str(goal["target_date"])))
            e_notes = st.text_input("Notes", value=str(goal["notes"]), max_chars=250)
            if st.form_submit_button("💾 Update Goal", type="primary"):
                if e_target <= 0:
                    st.error("Target amount must be greater than Rs. 0.00.")
                else:
                    try:
                        update_savings_goal(int(chosen_id), e_title, e_target, e_saved, e_date, e_notes)
                        st.session_state["savings_flash"] = (
                            "success",
                            f"Updated goal '{e_title.strip()}'.",
                        )
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Could not update goal: {exc}")

        del_key = "sav_confirm_delete_id"
        if st.session_state.get(del_key) == chosen_id:
            st.warning(
                f"Delete goal **'{goal['title']}'** and its recorded contribution history?"
            )
            dc1, dc2, _ = st.columns([1, 1, 3])
            with dc1:
                if st.button("✅ Confirm Delete", key=f"sav_del_yes_{chosen_id}", type="primary"):
                    delete_savings_goal(int(chosen_id))
                    st.session_state.pop(del_key, None)
                    st.session_state["savings_flash"] = (
                        "success",
                        f"Deleted goal '{goal['title']}'.",
                    )
                    st.rerun()
            with dc2:
                if st.button("Cancel", key=f"sav_del_no_{chosen_id}"):
                    st.session_state.pop(del_key, None)
                    st.rerun()
        else:
            if st.button("🗑️ Delete Goal", key=f"sav_del_req_{chosen_id}"):
                st.session_state[del_key] = chosen_id
                st.rerun()

with tab_log:
    contrib_df = get_savings_contributions_df()
    if contrib_df.empty:
        st.info("No contributions have been recorded yet.")
    else:
        show_c = contrib_df[["id", "date", "goal_title", "amount", "note"]].copy()
        show_c["amount"] = show_c["amount"].apply(format_inr)
        show_c = show_c.rename(
            columns={
                "id": "ID",
                "date": "Date",
                "goal_title": "Goal",
                "amount": "Amount",
                "note": "Note",
            }
        )
        st.dataframe(show_c, width="stretch", hide_index=True)

st.markdown(
    f'<div class="fw-disclaimer">ℹ️ Explicit savings only: FinWise AI never assumes unspent monthly income is saved. {escape_html(EDUCATIONAL_DISCLAIMER)}</div>',
    unsafe_allow_html=True,
)
