"""Main Streamlit application entrypoint for Multi-Agent Campus Companion."""

from __future__ import annotations

import html

import streamlit as st

from agents.llm_client import get_max_steps, get_mode
from database.db import init_db
from ui.pages import (
    agent_workspace,
    command_centre,
    database_explorer,
    projects,
    research,
    review_results,
    settings,
    workflow_runs,
)
from ui.styles import inject_saas_css, status_badge_html

PAGES = {
    "Command Centre": command_centre.render,
    "Projects": projects.render,
    "Agent Workspace": agent_workspace.render,
    "Workflow Runs": workflow_runs.render,
    "Research": research.render,
    "Review & Results": review_results.render,
    "Database Explorer": database_explorer.render,
    "Settings": settings.render,
}


def main() -> None:
    """Initialize SQLite, render SaaS sidebar navigation, and display the active page."""
    st.set_page_config(
        page_title="Multi-Agent Campus Companion",
        layout="wide",
    )
    inject_saas_css()
    init_db()

    if "active_page" not in st.session_state or st.session_state["active_page"] not in PAGES:
        st.session_state["active_page"] = "Command Centre"

    active_page = st.session_state["active_page"]

    # Sidebar brand header and clean button-based navigation (no radio dots)
    with st.sidebar:
        st.markdown(
            '<div class="sb-brand">'
            '<div class="sb-logo">CC</div>'
            '<div>'
            '<div class="sb-title">Campus Companion</div>'
            '<div class="sb-sub">Multi-Agent AI Platform</div>'
            "</div>"
            "</div>",
            unsafe_allow_html=True,
        )

        for page_name in PAGES:
            is_active = page_name == active_page
            if st.button(
                page_name,
                type="primary" if is_active else "secondary",
                key=f"nav_btn_{page_name}",
                width="stretch",
            ):
                if page_name != active_page:
                    st.session_state["active_page"] = page_name
                    st.rerun()

        st.divider()
        mode = get_mode()
        mode_label = "Mock Mode" if mode == "mock" else "Live LLM"
        st.caption(f"Engine: {mode_label}")
        st.caption(f"MAX_STEPS: {get_max_steps()}")

    # Top Header Bar with Breadcrumbs and Mode Badge
    mode = get_mode()
    mode_badge = status_badge_html(
        "completed" if mode == "llm" else "in_progress",
        "LIVE LLM" if mode == "llm" else "MOCK MODE",
    )
    st.markdown(
        f'<div class="saas-topbar">'
        f'<div class="saas-breadcrumb">Campus Companion &nbsp;/&nbsp; <strong>{html.escape(active_page)}</strong></div>'
        f"<div>{mode_badge}</div>"
        f"</div>",
        unsafe_allow_html=True,
    )

    try:
        PAGES[active_page]()
    except Exception as exc:
        st.error(f"An unexpected UI error occurred: {exc}")


if __name__ == "__main__":
    main()
