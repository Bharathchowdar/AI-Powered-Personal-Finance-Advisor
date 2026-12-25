"""AI Financial Advisor Chatbot Page (MOURI TECH® Light Theme)."""

from __future__ import annotations

import streamlit as st

from ai_advisor import (
    DEFAULT_OLLAMA_MODEL,
    DEFAULT_OLLAMA_URL,
    answer_finance_question,
    generate_ollama_chat_reply,
)
from database import get_available_months, get_budgets_df, get_savings_goals_df, get_transactions_df
from finance_engine import calculate_summary, filter_df_by_month
from utils import (
    EDUCATIONAL_DISCLAIMER,
    current_month_key,
    escape_html,
    format_inr,
    format_pct,
    month_label,
)

# Clean chat layout polish harmonized with the MOURI TECH® light theme
st.markdown(
    """
    <style>
    .chat-hero {
        background: linear-gradient(125deg, #151E54 0%, #1F2C74 48%, #2067A7 80%, #2291C7 100%);
        border-radius: 22px;
        padding: 1.3rem 1.7rem;
        box-shadow: 0 12px 28px rgba(31, 44, 116, 0.16);
        margin-bottom: 1rem;
    }
    .chat-hero h1 { margin: 0; color: #FFFFFF !important; font-size: 1.62rem; font-weight: 800; }
    .chat-hero p  { margin: 0.25rem 0 0 0; color: #DCEEF9 !important; font-size: 0.89rem; }
    .chat-stat-pill {
        background: #FFFFFF;
        border: 1px solid #DCE4F0;
        border-radius: 14px;
        padding: 0.7rem 1rem;
        margin-bottom: 0.7rem;
        box-shadow: 0 4px 12px rgba(31, 44, 116, 0.04);
    }
    .chat-stat-label { font-size: 0.7rem; text-transform: uppercase; letter-spacing: 0.1em; color: #6B7280; font-weight: 700; }
    .chat-stat-val   { font-size: 1.18rem; font-weight: 800; color: #1F2C74; font-variant-numeric: tabular-nums; margin-top: 0.15rem; }
    [data-testid="stChatMessage"] {
        background: #FFFFFF;
        border: 1px solid #DCE4F0;
        border-radius: 18px;
        padding: 0.9rem 1.15rem;
        margin-bottom: 0.7rem;
        box-shadow: 0 4px 14px rgba(31, 44, 116, 0.04);
    }
    [data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) {
        background: #EAF5FC;
        border-color: #B8DDF3;
    }
    .chat-meta-tag { font-size: 0.72rem; color: #6B7280; margin-top: 0.3rem; }
    .block-container .stButton > button { border-radius: 999px !important; font-size: 0.82rem !important; padding: 0.38rem 0.85rem !important; }
    </style>
    """,
    unsafe_allow_html=True,
)

# ---------------------------------------------------------------------------
# Load Live Financial Context
# ---------------------------------------------------------------------------
all_tx_df = get_transactions_df()
budgets_df = get_budgets_df()
goals_df = get_savings_goals_df()
months = get_available_months()
default_m = months[0] if months else current_month_key()
if default_m not in months:
    months = [default_m] + months

# Header + Clear Chat
hc1, hc2 = st.columns([3.8, 0.9])
with hc1:
    st.markdown(
        """
        <div class="chat-hero">
            <h1>💬 FinWise AI Chatbot</h1>
            <p>Ask questions about your income, expenses, budgets, trends, and savings goals — powered by verified local data.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
with hc2:
    st.write("")
    if st.button("🧹 Clear Chat", key="chatbot_clear_btn", width="stretch"):
        st.session_state.pop("chatbot_messages", None)
        st.rerun()

# Controls row: Month selector + Live Snapshot Pills
ctl1, ctl2, ctl3, ctl4 = st.columns([1.2, 1.0, 1.0, 1.0])
with ctl1:
    sel_month = st.selectbox(
        "Context Month",
        options=months,
        format_func=month_label,
        key="chatbot_month_select",
    )

m_summary = calculate_summary(filter_df_by_month(all_tx_df, sel_month))
with ctl2:
    st.markdown(
        f'<div class="chat-stat-pill"><div class="chat-stat-label">Income</div>'
        f'<div class="chat-stat-val">{escape_html(format_inr(m_summary["total_income"]))}</div></div>',
        unsafe_allow_html=True,
    )
with ctl3:
    st.markdown(
        f'<div class="chat-stat-pill"><div class="chat-stat-label">Expenses</div>'
        f'<div class="chat-stat-val">{escape_html(format_inr(m_summary["total_expenses"]))}</div></div>',
        unsafe_allow_html=True,
    )
with ctl4:
    st.markdown(
        f'<div class="chat-stat-pill"><div class="chat-stat-label">Net Balance</div>'
        f'<div class="chat-stat-val">{escape_html(format_inr(m_summary["net_balance"]))}</div></div>',
        unsafe_allow_html=True,
    )

# Optional Local Ollama Settings
with st.expander("⚙️ Optional: Enhance replies with local Ollama (off by default)", expanded=False):
    use_ollama = st.toggle(
        "Use local Ollama to phrase replies (sends aggregated summary only, falls back automatically)",
        value=False,
        key="chatbot_use_ollama",
    )
    oc1, oc2 = st.columns(2)
    with oc1:
        ollama_url = st.text_input("Ollama URL", value=DEFAULT_OLLAMA_URL, key="chatbot_ollama_url")
    with oc2:
        ollama_model = st.text_input("Model Name", value=DEFAULT_OLLAMA_MODEL, key="chatbot_ollama_model")

# Initialize welcome message
if "chatbot_messages" not in st.session_state:
    st.session_state["chatbot_messages"] = [
        {
            "role": "assistant",
            "content": (
                f"Hi! I'm your **FinWise AI Financial Advisor** chatbot. "
                f"I'm currently looking at **{month_label(sel_month)}** "
                f"(Income: **{format_inr(m_summary['total_income'])}**, "
                f"Expenses: **{format_inr(m_summary['total_expenses'])}**, "
                f"Surplus Rate: **{format_pct(m_summary['surplus_rate'], not_set_label='N/A')}**).\n\n"
                "Click a quick question below or type anything about your finances!"
            ),
            "meta": "Verified local SQLite summary • Educational only",
        }
    ]

# Quick prompt suggestion chips
st.caption("Quick questions:")
quick_prompts = [
    "Give me my monthly summary",
    "Am I over budget anywhere?",
    "What is my top spending category?",
    "How are my savings goals doing?",
    "Compare this month to last month",
    "How can I save more?",
]
clicked_prompt: str | None = None
qcols = st.columns(3)
for idx, qp in enumerate(quick_prompts):
    with qcols[idx % 3]:
        if st.button(qp, key=f"chatbot_chip_{idx}", width="stretch"):
            clicked_prompt = qp

# Render conversation history
for msg in st.session_state["chatbot_messages"]:
    avatar = "🤖" if msg["role"] == "assistant" else "👤"
    with st.chat_message(msg["role"], avatar=avatar):
        st.markdown(msg["content"])
        if msg.get("meta"):
            st.markdown(
                f'<div class="chat-meta-tag">{escape_html(msg["meta"])}</div>',
                unsafe_allow_html=True,
            )

# Handle user input
typed_prompt = st.chat_input("Ask FinWise AI about your income, expenses, budgets, or savings goals...")
user_prompt = clicked_prompt or typed_prompt

if user_prompt:
    st.session_state["chatbot_messages"].append({"role": "user", "content": user_prompt})
    with st.chat_message("user", avatar="👤"):
        st.markdown(user_prompt)

    base = answer_finance_question(
        question=user_prompt,
        transactions_df=all_tx_df,
        budgets_df=budgets_df,
        goals_df=goals_df,
        month_key=sel_month,
    )

    if use_ollama and base["source"] != "policy_guardrail":
        with st.spinner("Generating local Ollama reply..."):
            enhanced = generate_ollama_chat_reply(
                question=user_prompt,
                base_result=base,
                model=ollama_model,
                base_url=ollama_url,
            )
        reply_text = enhanced["reply"]
        meta_note = enhanced["note"]
    else:
        reply_text = base["reply"]
        meta_note = (
            "Educational policy guardrail"
            if base["source"] == "policy_guardrail"
            else f"Verified local Python engine ({month_label(sel_month)})"
        )

    st.session_state["chatbot_messages"].append(
        {"role": "assistant", "content": reply_text, "meta": meta_note}
    )
    with st.chat_message("assistant", avatar="🤖"):
        st.markdown(reply_text)
        st.markdown(
            f'<div class="chat-meta-tag">{escape_html(meta_note)}</div>',
            unsafe_allow_html=True,
        )

st.markdown(
    f'<div class="fw-disclaimer">ℹ️ {escape_html(EDUCATIONAL_DISCLAIMER)}</div>',
    unsafe_allow_html=True,
)
