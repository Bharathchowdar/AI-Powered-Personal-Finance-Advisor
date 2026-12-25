"""Module 5: AI Financial Advisor (Rule-Based Engine + Optional Local Ollama)."""

from __future__ import annotations

import streamlit as st

from ai_advisor import (
    DEFAULT_OLLAMA_MODEL,
    DEFAULT_OLLAMA_URL,
    check_ollama_status,
    generate_ollama_explanation,
    generate_rule_based_insights,
)
from database import get_available_months, get_budgets_df, get_savings_goals_df, get_transactions_df
from utils import (
    EDUCATIONAL_DISCLAIMER,
    current_month_key,
    escape_html,
    format_inr,
    format_pct,
    month_label,
    render_hero,
    render_insight_card,
    render_kpi_card,
)

st.markdown(
    render_hero(
        "AI Financial Advisor",
        "Explainable rule-based analysis computed by Python, with optional local Ollama natural-language summaries.",
        badge_text="Module 5 • 100% Local & Educational",
    ),
    unsafe_allow_html=True,
)

all_tx_df = get_transactions_df()
budgets_df = get_budgets_df()
goals_df = get_savings_goals_df()
months = get_available_months()
default_m = months[0] if months else current_month_key()
if default_m not in months:
    months = [default_m] + months

c1, c2 = st.columns([1.2, 2.8])
with c1:
    sel_month = st.selectbox(
        "Analysis Month",
        options=months,
        format_func=month_label,
        key="ai_month_select",
    )
with c2:
    st.info(
        "🔒 **Privacy & Accuracy Guarantee:** All financial math runs deterministically in Python first. "
        "No raw transaction descriptions or credentials are ever sent anywhere. "
        "If Ollama is enabled, it only receives aggregated monthly totals."
    )

# Always compute deterministic rule-based insights first
analysis = generate_rule_based_insights(all_tx_df, budgets_df, goals_df, sel_month)
snap = analysis["snapshot"]
s = snap["summary"]

# Snapshot KPIs referenced by insights
k1, k2, k3, k4 = st.columns(4)
with k1:
    st.markdown(
        render_kpi_card(
            "Income Analyzed",
            format_inr(s["total_income"]),
            month_label(sel_month),
            accent="green",
        ),
        unsafe_allow_html=True,
    )
with k2:
    st.markdown(
        render_kpi_card(
            "Expenses Analyzed",
            format_inr(s["total_expenses"]),
            f"Ratio: {format_pct(s['expense_ratio'], not_set_label='N/A')}",
            accent="red" if (s["expense_ratio"] is not None and s["expense_ratio"] >= 80) else "navy",
        ),
        unsafe_allow_html=True,
    )
with k3:
    st.markdown(
        render_kpi_card(
            "Estimated Surplus",
            format_inr(s["net_balance"]),
            f"Rate: {format_pct(s['surplus_rate'], not_set_label='N/A')}",
            accent="blue" if s["net_balance"] >= 0 else "red",
        ),
        unsafe_allow_html=True,
    )
with k4:
    st.markdown(
        render_kpi_card(
            "Discretionary Total",
            format_inr(snap["discretionary_total"]),
            "Food, Shopping, Fun & Subs",
            accent="amber",
        ),
        unsafe_allow_html=True,
    )

st.write("")

# Section 1: Deterministic Rule-Based Insights (always available)
st.markdown("### 📐 Transparent Rule-Based Insights")
st.caption(
    "Every suggestion below cites exact calculated numbers and shows the rule that triggered it."
)

insights = analysis["insights"]
sev_filter = st.radio(
    "Filter insights by priority",
    options=["All", "Alerts & Warnings", "Positive & Info"],
    horizontal=True,
    key="ai_sev_filter",
)
if sev_filter == "Alerts & Warnings":
    visible_insights = [i for i in insights if i["severity"] in ("critical", "warning")]
elif sev_filter == "Positive & Info":
    visible_insights = [i for i in insights if i["severity"] in ("positive", "info")]
else:
    visible_insights = insights

if not visible_insights:
    st.success("No warnings or alerts triggered for this filter — looking good!")
else:
    col_l, col_r = st.columns(2)
    for idx, ins in enumerate(visible_insights):
        with (col_l if idx % 2 == 0 else col_r):
            st.markdown(render_insight_card(ins), unsafe_allow_html=True)

st.write("")

# Section 2: Optional Local Ollama Natural-Language Explanation
st.markdown("### 🧠 Optional Local LLM Explanation (Ollama)")
st.caption(
    "Connects locally to Ollama on your computer (`localhost:11434`). No paid APIs or API keys required. "
    "If Ollama is unavailable or the model is missing, FinWise AI safely falls back to the rule-based insights above."
)

with st.expander("Configure Local Ollama & Generate Summary", expanded=True):
    oc1, oc2, oc3 = st.columns([1.6, 1.4, 1.0])
    with oc1:
        ollama_url = st.text_input(
            "Ollama Local URL",
            value=DEFAULT_OLLAMA_URL,
            key="ollama_url_input",
            help="Default local endpoint is http://localhost:11434",
        )
    with oc2:
        ollama_model = st.text_input(
            "Ollama Model Name",
            value=DEFAULT_OLLAMA_MODEL,
            key="ollama_model_input",
            help="Example: llama3.2:latest, mistral, phi3, gemma2:2b",
        )
    with oc3:
        st.write("")
        check_btn = st.button("🔌 Check Ollama Status", width="stretch")

    if check_btn:
        st.session_state["ollama_status"] = check_ollama_status(base_url=ollama_url)

    status = st.session_state.get("ollama_status")
    if status:
        if status["available"]:
            models_str = ", ".join(status["models"]) if status["models"] else "None installed yet"
            st.success(f"✅ Ollama is reachable at `{status['url']}`. Installed models: **{models_str}**")
            if status["models"]:
                picked = st.selectbox(
                    "Or pick an installed model",
                    options=status["models"],
                    key="ollama_installed_pick",
                )
                if picked:
                    ollama_model = picked
        else:
            st.warning(
                f"⚠️ {status['error']} Don't worry — the deterministic rule-based insights above work completely offline."
            )

    opt_in = st.checkbox(
        "I opt in to sending the aggregated numeric summary (no raw descriptions or personal credentials) to my local Ollama server.",
        value=False,
        key="ollama_opt_in",
    )

    gen_btn = st.button(
        "✨ Generate Natural-Language Explanation",
        type="primary",
        disabled=(not opt_in) or (s["total_transactions"] == 0),
    )
    if gen_btn:
        with st.spinner(f"Asking local Ollama ({ollama_model}) to summarize verified metrics..."):
            llm_res = generate_ollama_explanation(
                analysis=analysis,
                model=ollama_model,
                base_url=ollama_url,
            )
            st.session_state["ollama_last_result"] = llm_res

    last_res = st.session_state.get("ollama_last_result")
    if last_res:
        if last_res["success"]:
            st.markdown(
                f"""
                <div class="fw-card" style="border-left:4px solid #0D8A6A;margin-top:0.75rem;">
                    <div class="fw-card-title">🤖 Ollama Explanation ({escape_html(last_res['model'])})</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            st.markdown(last_res["text"])
            if last_res.get("unverified_numbers"):
                st.warning(
                    "⚠️ **Verification Check:** The explanation contained numeric value(s) not directly "
                    "in the calculated Python summary: "
                    + ", ".join(last_res["unverified_numbers"])
                    + ". Always rely on the verified KPI cards and rule-based cards above."
                )
            st.caption(last_res["message"])
        else:
            st.warning(f"↩️ **Fallback Active:** {last_res['message']}")

st.markdown(
    f'<div class="fw-disclaimer">⚠️ <strong>Educational Notice:</strong> {escape_html(EDUCATIONAL_DISCLAIMER)}</div>',
    unsafe_allow_html=True,
)
