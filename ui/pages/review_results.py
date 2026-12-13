"""Page 6: Review & Results — Approval status, missing requirements, and final plan."""

from __future__ import annotations

import streamlit as st

from database.db import get_result, get_tasks_for_project
from ui.helpers import parse_latest_agent_rows, select_active_project
from ui.styles import render_page_header, status_badge_html


def render() -> None:
    """Render Reviewer feedback, quality checks, improvement items, and the final plan."""
    render_page_header(
        "Review & Results",
        "Inspect Reviewer approval status, missing requirements, improvements, and final stored plans.",
    )

    project = select_active_project("Select Project", key="review_project_select")
    if project is None:
        st.info("No projects available yet. Create one on the Projects page first.")
        return

    pid = project["project_id"]
    tasks = get_tasks_for_project(pid)
    _, latest_json = parse_latest_agent_rows(tasks)
    reviewer_out = latest_json.get("Reviewer")
    result = get_result(pid)

    left_col, right_col = st.columns(2)

    with left_col:
        with st.container(border=True):
            st.markdown("**Reviewer Audit & Feedback**")
            if reviewer_out is None:
                st.info("No Reviewer evaluation stored yet. Run the workflow to review this project.")
            else:
                verdict = str(reviewer_out.get("verdict", "needs_improvement"))
                st.markdown(
                    "**Approval Status:** " + status_badge_html(verdict),
                    unsafe_allow_html=True,
                )
                st.write(reviewer_out.get("feedback", ""))

                st.markdown("**Quality Criteria**")
                checks = reviewer_out.get("checks", {})
                for key, label in (
                    ("covers_goal", "Covers expected outcome deliverables"),
                    ("has_actionable_tasks", "Every task starts with an action verb"),
                    ("has_source_references", "Includes valid source references"),
                ):
                    passed = bool(checks.get(key))
                    badge = status_badge_html("passed" if passed else "failed", "Passed" if passed else "Failed")
                    st.markdown(f"{badge} &nbsp; {label}", unsafe_allow_html=True)

                changes = reviewer_out.get("requested_changes", [])
                st.write("")
                st.markdown("**Missing Requirements / Suggested Improvements**")
                if not changes:
                    st.success("All review criteria passed. No improvements required.")
                else:
                    for item in changes:
                        st.warning(item)

    with right_col:
        with st.container(border=True):
            st.markdown("**Final Plan & Stored Workflow Result**")
            st.markdown("**Project Status:** " + status_badge_html(project["status"]), unsafe_allow_html=True)

            if result is None:
                st.info("No final plan saved in project_results yet.")
            else:
                st.caption(f"Saved at: {result['created_at']}")
                st.code(result["final_plan"], language=None, wrap_lines=True)
                st.markdown("**Stored Reviewer Summary**")
                if project["status"] == "completed":
                    st.success(result["reviewer_feedback"])
                else:
                    st.warning(result["reviewer_feedback"])
