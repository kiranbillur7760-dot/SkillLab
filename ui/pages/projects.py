"""Page 2: Projects — Create projects, search/filter the list, and inspect project details."""

from __future__ import annotations

import streamlit as st

from database.db import (
    VALID_PROJECT_STATUSES,
    create_project,
    find_duplicate_project,
    get_messages,
    get_project,
    get_result,
    get_tasks_for_project,
    list_projects,
    validate_project_input,
)
from ui.helpers import format_project_option
from ui.styles import render_page_header, status_badge_html


def _render_create_form() -> None:
    """Render the validated project creation form."""
    with st.form("create_project_form", clear_on_submit=False):
        col1, col2 = st.columns(2)
        student_name = col1.text_input("Student Name", placeholder="e.g., Aarav Mehta")
        event_name = col2.text_input("Event Name", placeholder="e.g., Smart Campus Hackathon")
        topic = st.text_input(
            "Topic",
            placeholder="e.g., AI Attendance System Prototype and 3-Minute Pitch",
        )
        expected_outcome = st.text_area(
            "Expected Outcome",
            placeholder="e.g., Deliver a working demo prototype and 3-minute pitch deck before judging.",
        )
        submitted = st.form_submit_button("Create Project", type="primary")

    if submitted:
        try:
            is_valid, errors, cleaned = validate_project_input(
                student_name, event_name, topic, expected_outcome
            )
            if not is_valid:
                for err in errors:
                    st.error(err)
                return

            duplicate = find_duplicate_project(
                cleaned["student_name"],
                cleaned["event_name"],
                cleaned["topic"],
            )
            if duplicate is not None:
                st.error(
                    f"Duplicate project: '{cleaned['student_name']}' already has a project "
                    f"for '{cleaned['event_name']} - {cleaned['topic']}' "
                    f"(Project ID #{duplicate['project_id']})."
                )
                return

            new_id = create_project(
                cleaned["student_name"],
                cleaned["event_name"],
                cleaned["topic"],
                cleaned["expected_outcome"],
            )
            st.session_state["selected_project_id"] = new_id
            st.session_state["projects_detail_select"] = new_id
            st.toast(f"Project #{new_id} created successfully.")
            st.success(f"Project created successfully! Project ID: #{new_id}")
        except Exception as exc:
            st.error(f"Could not create project: {exc}")


def render() -> None:
    """Render the Projects management workspace."""
    render_page_header(
        "Projects",
        "Create new campus preparation projects, search existing ones, and inspect details.",
    )

    with st.expander("+ Create New Project", expanded=False):
        _render_create_form()

    projects = list_projects()
    if not projects:
        st.info("No projects stored yet. Expand '+ Create New Project' above to add one.")
        return

    with st.container(border=True):
        filter_col1, filter_col2 = st.columns([2.2, 1])
        search_text = filter_col1.text_input(
            "Search Projects",
            placeholder="Search by student, event, or topic...",
            key="projects_search_input",
        ).strip().lower()

        status_options = ["all"] + sorted(VALID_PROJECT_STATUSES)
        status_filter = filter_col2.selectbox(
            "Filter by Status",
            options=status_options,
            format_func=lambda s: "All Statuses" if s == "all" else s.replace("_", " ").title(),
            key="projects_status_filter",
        )

        filtered_projects = []
        for proj in projects:
            if status_filter != "all" and proj["status"] != status_filter:
                continue
            if search_text:
                combined = (
                    f"{proj['project_id']} {proj['student_name']} "
                    f"{proj['event_name']} {proj['topic']} {proj['expected_outcome']}"
                ).lower()
                if search_text not in combined:
                    continue
            filtered_projects.append(proj)

        st.markdown(f"**Project List ({len(filtered_projects)})**")
        if not filtered_projects:
            st.info("No projects match your current search or filter.")
        else:
            st.dataframe(
                [
                    {
                        "ID": p["project_id"],
                        "Student": p["student_name"],
                        "Event": p["event_name"],
                        "Topic": p["topic"],
                        "Status": p["status"],
                    }
                    for p in filtered_projects
                ],
                width="stretch",
                hide_index=True,
            )

    st.write("")
    with st.container(border=True):
        st.markdown("**Project Details & History**")
        detail_ids = [p["project_id"] for p in (filtered_projects or projects)]
        options = {p["project_id"]: format_project_option(p) for p in projects}

        current_id = st.session_state.get("selected_project_id")
        if current_id not in detail_ids:
            current_id = detail_ids[0]
        st.session_state["projects_detail_select"] = current_id

        def _sync_detail_select() -> None:
            st.session_state["selected_project_id"] = st.session_state["projects_detail_select"]

        chosen_id = st.selectbox(
            "Open Project Details",
            options=detail_ids,
            format_func=lambda pid: options[pid],
            key="projects_detail_select",
            on_change=_sync_detail_select,
        )
        st.session_state["selected_project_id"] = chosen_id

        project = get_project(chosen_id)
        if project is None:
            return

        head_left, head_right = st.columns([3.5, 1])
        head_left.markdown(f"**#{project['project_id']} · {project['topic']}**")
        head_left.caption(f"{project['student_name']} · {project['event_name']}")
        head_right.markdown(status_badge_html(project["status"]), unsafe_allow_html=True)

        st.write(f"**Expected Outcome:** {project['expected_outcome']}")

        btn_col1, btn_col2, _ = st.columns([1, 1, 2.2])
        if btn_col1.button("Run Workflow", type="primary", key="proj_open_wf", width="stretch"):
            st.session_state["active_page"] = "Workflow Runs"
            st.rerun()
        if btn_col2.button("Review & Results", key="proj_open_rev", width="stretch"):
            st.session_state["active_page"] = "Review & Results"
            st.rerun()

        tab_tasks, tab_history, tab_result = st.tabs(
            ["Project Tasks", "Workflow History", "Final Result"]
        )
        with tab_tasks:
            tasks = get_tasks_for_project(chosen_id)
            if not tasks:
                st.info("No tasks executed yet for this project.")
            else:
                st.dataframe(
                    [
                        {
                            "Task ID": t["task_id"],
                            "Agent": t["agent_name"],
                            "Description": t["task_description"],
                            "Status": t["task_status"],
                        }
                        for t in tasks
                    ],
                    width="stretch",
                    hide_index=True,
                )

        with tab_history:
            messages = get_messages(chosen_id)
            if not messages:
                st.info("No workflow messages recorded yet.")
            else:
                st.dataframe(
                    [
                        {
                            "From": m["from_agent"],
                            "To": m["to_agent"],
                            "Message": m["message_content"],
                            "Time": m["created_at"],
                        }
                        for m in messages
                    ],
                    width="stretch",
                    hide_index=True,
                )

        with tab_result:
            result = get_result(chosen_id)
            if not result:
                st.info("No final result stored yet. Run the workflow first.")
            else:
                st.caption(f"Saved at: {result['created_at']}")
                st.code(result["final_plan"], language=None, wrap_lines=True)
                st.info(f"Reviewer Feedback: {result['reviewer_feedback']}")
