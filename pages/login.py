"""Branded Login & Local Account Registration Page for FinWise AI (MOURI TECH® theme)."""

from __future__ import annotations

import streamlit as st

from database import authenticate_user, count_users, create_user
from utils import (
    APP_NAME,
    APP_TAGLINE,
    EDUCATIONAL_DISCLAIMER,
    escape_html,
    get_logo_base64,
)

# Hide sidebar completely on the login screen for a clean enterprise portal feel
st.markdown(
    """
    <style>
    [data-testid="stSidebar"],
    [data-testid="collapsedControl"] {
        display: none !important;
    }
    .stApp {
        background:
            radial-gradient(circle at 12% 18%, rgba(34, 145, 199, 0.14) 0%, transparent 42%),
            radial-gradient(circle at 88% 82%, rgba(31, 44, 116, 0.14) 0%, transparent 46%),
            linear-gradient(135deg, #F2F6FC 0%, #FFFFFF 52%, #EDF4FB 100%);
    }
    .block-container {
        max-width: 1080px !important;
        padding-top: 2.6rem !important;
        padding-bottom: 2.2rem !important;
    }
    .mt-login-brand {
        background: linear-gradient(155deg, #131B4F 0%, #1F2C74 42%, #2067A7 78%, #2291C7 100%);
        color: #FFFFFF;
        border-radius: 24px;
        padding: 2.4rem 2.15rem;
        box-shadow: 0 22px 48px rgba(20, 30, 85, 0.22);
        border: 1px solid rgba(255, 255, 255, 0.16);
        min-height: 520px;
        display: flex;
        flex-direction: column;
        justify-content: space-between;
        position: relative;
        overflow: hidden;
    }
    .mt-login-brand::after {
        content: "";
        position: absolute;
        width: 260px;
        height: 260px;
        border-radius: 50%;
        background: radial-gradient(circle, rgba(255, 255, 255, 0.16) 0%, transparent 70%);
        right: -70px;
        bottom: -80px;
        pointer-events: none;
    }
    .mt-logo-frame {
        background: #FFFFFF;
        border-radius: 16px;
        padding: 0.95rem 1.35rem;
        display: inline-flex;
        align-items: center;
        justify-content: center;
        box-shadow: 0 10px 26px rgba(13, 21, 61, 0.20);
        max-width: 255px;
    }
    .mt-logo-frame img {
        width: 100%;
        height: auto;
        display: block;
    }
    .mt-login-brand h1 {
        font-family: 'Plus Jakarta Sans', sans-serif !important;
        color: #FFFFFF !important;
        font-size: 2.05rem;
        font-weight: 800;
        letter-spacing: -0.025em;
        margin: 1.65rem 0 0.35rem 0;
        line-height: 1.15;
    }
    .mt-login-brand .mt-sub {
        color: #D7ECFA;
        font-size: 0.96rem;
        line-height: 1.55;
        margin: 0 0 1.35rem 0;
    }
    .mt-feature-list {
        list-style: none;
        padding: 0;
        margin: 0;
    }
    .mt-feature-list li {
        color: #EAF5FC;
        font-size: 0.88rem;
        padding: 0.42rem 0;
        display: flex;
        align-items: center;
        gap: 0.55rem;
        border-bottom: 1px solid rgba(255, 255, 255, 0.11);
    }
    .mt-feature-list li:last-child {
        border-bottom: none;
    }
    .mt-login-foot {
        font-size: 0.74rem;
        color: #B8D9EE;
        margin-top: 1.6rem;
        letter-spacing: 0.03em;
    }
    .mt-auth-heading {
        font-family: 'Plus Jakarta Sans', sans-serif;
        color: #1F2C74;
        font-size: 1.5rem;
        font-weight: 800;
        letter-spacing: -0.02em;
        margin: 0.1rem 0 0.2rem 0;
    }
    .mt-auth-sub {
        color: #6B7280;
        font-size: 0.88rem;
        margin: 0 0 1rem 0;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

logo_b64 = get_logo_base64()
logo_html = (
    f'<img src="data:image/png;base64,{logo_b64}" alt="MOURI TECH Logo" />'
    if logo_b64
    else '<strong style="color:#1F2C74;font-size:1.15rem;">MOURI <span style="color:#808080;">TECH®</span></strong>'
)

existing_users = count_users()

left_col, right_col = st.columns([1.05, 1.0], gap="large")

with left_col:
    st.markdown(
        f"""
        <div class="mt-login-brand">
            <div>
                <div class="mt-logo-frame">{logo_html}</div>
                <h1>{escape_html(APP_NAME)}</h1>
                <p class="mt-sub">
                    {escape_html(APP_TAGLINE)} &mdash; a smart, private workspace to track
                    income, control monthly budgets, monitor savings goals, and inspect
                    transparent financial insights.
                </p>
                <ul class="mt-feature-list">
                    <li>✦ &nbsp;100% local SQLite storage with CSV import &amp; export</li>
                    <li>✦ &nbsp;Category budget alerts &amp; explicit savings tracking</li>
                    <li>✦ &nbsp;Deterministic rules + optional local Ollama advisor</li>
                    <li>✦ &nbsp;Interactive Plotly dashboards &amp; downloadable reports</li>
                </ul>
            </div>
            <div class="mt-login-foot">
                MOURI TECH&reg; Branded Edition &nbsp;&bull;&nbsp; Local Single-Workspace Access
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

with right_col:
    st.markdown(
        '<div class="mt-auth-heading">Welcome Back</div>'
        '<p class="mt-auth-sub">Sign in to access your FinWise AI workspace, or create a local account.</p>',
        unsafe_allow_html=True,
    )

    if "auth_flash" in st.session_state:
        kind, msg = st.session_state.pop("auth_flash")
        getattr(st, kind)(msg)

    if existing_users == 0:
        tab_signup, tab_signin = st.tabs(["✨ Create Account", "🔐 Sign In"])
    else:
        tab_signin, tab_signup = st.tabs(["🔐 Sign In", "✨ Create Account"])

    with tab_signin:
        if existing_users == 0:
            st.info("No local account exists yet — switch to **Create Account** to register first.")
        with st.form("login_form", clear_on_submit=False):
            identifier = st.text_input(
                "Username or Email",
                placeholder="Enter your username or email",
                key="login_identifier",
            )
            password = st.text_input(
                "Password",
                type="password",
                placeholder="Enter your password",
                key="login_password",
            )
            sign_in_btn = st.form_submit_button(
                "Sign In to FinWise AI →",
                type="primary",
                width="stretch",
            )
            if sign_in_btn:
                if not identifier.strip() or not password:
                    st.error("Please enter both your username/email and password.")
                else:
                    user = authenticate_user(identifier, password)
                    if user is None:
                        st.error("Invalid username/email or password. Please try again.")
                    else:
                        st.session_state["auth_user"] = user
                        st.rerun()

    with tab_signup:
        with st.form("signup_form", clear_on_submit=False):
            full_name = st.text_input(
                "Full Name",
                placeholder="e.g., Bharath G",
                max_chars=80,
                key="signup_name",
            )
            su_col1, su_col2 = st.columns(2)
            with su_col1:
                username = st.text_input(
                    "Username",
                    placeholder="e.g., bharath.g",
                    max_chars=32,
                    key="signup_username",
                )
            with su_col2:
                email = st.text_input(
                    "Email",
                    placeholder="you@example.com",
                    max_chars=120,
                    key="signup_email",
                )
            pw1 = st.text_input(
                "Password (min. 8 characters)",
                type="password",
                placeholder="Create a strong app password",
                key="signup_pw1",
            )
            pw2 = st.text_input(
                "Confirm Password",
                type="password",
                placeholder="Re-enter your password",
                key="signup_pw2",
            )
            create_btn = st.form_submit_button(
                "Create Local Account & Enter →",
                type="primary",
                width="stretch",
            )
            if create_btn:
                if pw1 != pw2:
                    st.error("Passwords do not match. Please re-enter them.")
                else:
                    try:
                        new_user = create_user(full_name, username, email, pw1)
                        st.session_state["auth_user"] = new_user
                        st.rerun()
                    except ValueError as exc:
                        st.error(str(exc))
                    except Exception as exc:
                        st.error(f"Could not create account: {exc}")

    st.markdown(
        f"""
        <div class="fw-disclaimer" style="margin-top:1rem;">
            🔒 <strong>Security Note:</strong> Passwords are stored locally in SQLite using
            salted PBKDF2-HMAC-SHA256 hashing. Never enter banking passwords, PINs, or card numbers.<br/>
            {escape_html(EDUCATIONAL_DISCLAIMER)}
        </div>
        """,
        unsafe_allow_html=True,
    )
