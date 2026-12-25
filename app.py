"""FinWise AI - Personal Finance Advisor (Streamlit Main Entry Point with MOURI TECH® Branding & Auth)."""

from __future__ import annotations

import streamlit as st

from database import get_db_stats, init_db
from utils import APP_NAME, CUSTOM_CSS, LOGO_PATH, SIDEBAR_LOGO_PATH, escape_html

# 1. Configure page first (must precede all other Streamlit commands)
st.set_page_config(
    page_title=f"{APP_NAME} — MOURI TECH®",
    page_icon=str(LOGO_PATH) if LOGO_PATH.exists() else "💠",
    layout="wide",
    initial_sidebar_state="expanded",
)

# 2. Ensure SQLite schema exists (starts empty — never auto-loads sample data)
init_db()

# 3. Apply MOURI TECH brand CSS theme globally
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

# 4. Authentication gate: show Login / Create Account page until signed in
auth_user = st.session_state.get("auth_user")
if not auth_user:
    login_nav = st.navigation(
        [st.Page("pages/login.py", title="Sign In", icon="🔐", default=True)],
        position="hidden",
    )
    login_nav.run()
    st.stop()

# 5. Place MOURI TECH logo at the top-left of the sidebar ABOVE "Overview"
if SIDEBAR_LOGO_PATH.exists():
    st.logo(str(SIDEBAR_LOGO_PATH), size="large")
elif LOGO_PATH.exists():
    st.logo(str(LOGO_PATH), size="large")

# 6. Authenticated multi-page navigation (including dedicated AI Chatbot page)
chatbot_page = st.Page("pages/chatbot.py", title="AI Chatbot", icon="💬", url_path="ai-chatbot")

pages = {
    "Overview": [
        st.Page("pages/dashboard.py", title="Dashboard", icon="📊", default=True),
        st.Page("pages/ai_insights.py", title="AI Financial Advisor", icon="🤖"),
        chatbot_page,
        st.Page("pages/analytics.py", title="Financial Analytics", icon="📈"),
    ],
    "Manage Finances": [
        st.Page("pages/income.py", title="Income", icon="💰"),
        st.Page("pages/expenses.py", title="Expenses", icon="🧾"),
        st.Page("pages/budgets.py", title="Budgets", icon="🎯"),
        st.Page("pages/savings.py", title="Savings Goals", icon="🏦"),
    ],
    "Data & Tools": [
        st.Page("pages/data_management.py", title="CSV & Data Management", icon="🗂️"),
    ],
}

nav = st.navigation(pages, position="sidebar")

# Run active page
nav.run()

# 7. Floating Chat Bubble button on all pages EXCEPT the Chatbot page itself
# Uses st.switch_page() so auth session, dark mode & chat history persist without reload.
if nav.url_path != "ai-chatbot":
    with st.container(key="fw_chat_bubble_wrap"):
        if st.button(
            "💬 Chat with FinWise AI",
            key="fw_chat_bubble_btn",
            help="Open the AI Financial Advisor Chatbot",
        ):
            st.switch_page(chatbot_page)

# 8. Sidebar user session card, Sign Out button & local DB stats
with st.sidebar:
    st.markdown(
        f"""
        <div class="fw-sidebar-user">
            <div style="font-weight:700;color:#FFFFFF;">👤 {escape_html(auth_user.get('full_name', 'User'))}</div>
            <div style="font-size:0.73rem;color:#9DD9F5;margin-top:0.1rem;">@{escape_html(auth_user.get('username', ''))}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if st.button("🚪 Sign Out", key="sidebar_signout_btn", width="stretch"):
        st.session_state.pop("auth_user", None)
        st.rerun()

try:
    stats = get_db_stats()
    with st.sidebar:
        st.markdown(
            f"""
            <div class="fw-sidebar-note">
                <strong>Local SQLite Storage</strong><br/>
                Transactions: <strong>{stats['transactions']:,}</strong><br/>
                Budgets: <strong>{stats['budgets']:,}</strong> &nbsp;|&nbsp;
                Goals: <strong>{stats['savings_goals']:,}</strong><br/>
                <span style="opacity:0.85;display:block;margin-top:0.4rem;">
                    Educational insights only. No investment, return, or tax advice.
                </span>
            </div>
            """,
            unsafe_allow_html=True,
        )
except Exception:
    pass
