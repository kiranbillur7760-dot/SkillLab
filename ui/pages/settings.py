"""Page 8: Settings — Read-only environment configuration and database diagnostics."""

from __future__ import annotations

import os

import streamlit as st

from agents.llm_client import get_max_steps, get_mode
from database.db import DEFAULT_DB_PATH, list_projects
from ui.helpers import load_knowledge_base
from ui.styles import render_page_header, status_badge_html


def render() -> None:
    """Display active environment configuration, mode status, and storage diagnostics."""
    render_page_header(
        "Settings",
        "View active configuration loaded from environment variables (secrets are never displayed).",
    )

    mode = get_mode()
    max_steps = get_max_steps()
    campus_mode_env = os.getenv("CAMPUS_MODE", "auto")
    kb_count = len(load_knowledge_base())
    project_count = len(list_projects())

    left_col, right_col = st.columns(2)

    with left_col:
        with st.container(border=True):
            st.markdown("**Execution Mode & Guardrails**")
            if mode == "mock":
                st.markdown(status_badge_html("in_progress", "Mock Mode (Rule-Based)"), unsafe_allow_html=True)
            else:
                st.markdown(status_badge_html("completed", "Live LLM Mode"), unsafe_allow_html=True)

            st.write(f"**CAMPUS_MODE env var:** `{campus_mode_env}`")
            st.write(f"**Configured MAX_STEPS:** `{max_steps}`")
            st.info(
                "To switch modes or test step limits, set CAMPUS_MODE, LLM_API_KEY, "
                "and MAX_STEPS in your .env file (never commit .env to Git)."
            )

    with right_col:
        with st.container(border=True):
            st.markdown("**Database & Knowledge Base Status**")
            st.write(f"**SQLite Database:** `{DEFAULT_DB_PATH.name}`")
            st.write(f"**Stored Projects:** `{project_count}`")
            st.write(f"**Knowledge Base Documents:** `{kb_count}`")
            if st.button("Refresh App State", key="settings_refresh_btn"):
                st.toast("Refreshed state from SQLite.")
                st.rerun()
