"""Page 1: Command Centre — KPIs, status breakdown, agent status, and recent activity."""

from __future__ import annotations

import html
import streamlit as st

from database.db import (
    PROJECT_STATUS_COMPLETED,
    PROJECT_STATUS_CREATED,
    PROJECT_STATUS_FAILED,
    PROJECT_STATUS_IN_PROGRESS,
    PROJECT_STATUS_NEEDS_REVISION,
    PROJECT_STATUS_STOPPED_STEP_LIMIT,
    get_messages,
    get_result,
    get_tasks_for_project,
    list_projects,
)
from ui.helpers import (
    parse_latest_agent_rows,
    render_agent_cards_html,
    render_kpi_grid,
    render_segmented_breakdown,
)
from ui.styles import render_page_header, status_badge_html


def render() -> None:
    """Render the main Command Centre dashboard using live SQLite records."""
    hdr_left, hdr_right = st.columns([3, 1.4])
    with hdr_left:
        render_page_header(
            "Command Centre",
            "Live overview of campus projects, agent availability, and recent workflow runs.",
        )
    with hdr_right:
        b1, b2 = st.columns(2)
        if b1.button("+ New Project", width="stretch", key="cc_new_proj"):
            st.session_state["active_page"] = "Projects"
            st.rerun()
        if b2.button("Run Workflow", type="primary", width="stretch", key="cc_run_wf"):
            st.session_state["active_page"] = "Workflow Runs"
            st.rerun()

    projects = list_projects()

    total_projects = len(projects)
    completed_count = 0
    active_count = 0
    total_tasks = 0
    total_messages = 0
    recent_runs: list[dict] = []
    recent_messages: list[dict] = []

    status_counts = {
        "completed": 0,
        "needs_revision": 0,
        "stopped_step_limit": 0,
        "created": 0,
        "in_progress": 0,
        "failed": 0,
    }

    for proj in projects:
        status = proj["status"]
        if status in status_counts:
            status_counts[status] += 1
        if status == PROJECT_STATUS_COMPLETED:
            completed_count += 1
        elif status in {
            PROJECT_STATUS_NEEDS_REVISION,
            PROJECT_STATUS_STOPPED_STEP_LIMIT,
            PROJECT_STATUS_CREATED,
            PROJECT_STATUS_IN_PROGRESS,
        }:
            active_count += 1

        pid = proj["project_id"]
        tasks = get_tasks_for_project(pid)
        messages = get_messages(pid)
        result = get_result(pid)

        total_tasks += len(tasks)
        total_messages += len(messages)
        for msg in messages:
            recent_messages.append({**msg, "topic": proj["topic"]})
        if result is not None:
            recent_runs.append({**result, **proj})

    # Clean 4-card equal-height KPI row
    render_kpi_grid(
        [
            ("Total Projects", total_projects, "SQLite projects table"),
            ("Active / Pending", active_count, "Created, revision, or step limit"),
            ("Completed Projects", completed_count, "Approved by Reviewer"),
            ("Agent Tasks Logged", total_tasks, f"{total_messages} messages recorded"),
        ]
    )

    # Row 2: Project Status Breakdown + Agent Availability Cards
    left_col, right_col = st.columns([1, 1.6])

    with left_col:
        with st.container(border=True):
            st.markdown("**Project Status Breakdown**")
            st.caption("Distribution across all projects in SQLite")
            render_segmented_breakdown(
                [
                    ("Completed", status_counts["completed"], "#22C55E"),
                    ("Needs Revision", status_counts["needs_revision"], "#F59E0B"),
                    ("Stopped (Step Limit)", status_counts["stopped_step_limit"], "#D97706"),
                    ("Created / Ready", status_counts["created"], "#4F6BFF"),
                    ("In Progress", status_counts["in_progress"], "#38BDF8"),
                    ("Failed", status_counts["failed"], "#EF4444"),
                ],
                "Create a project to view status breakdown.",
            )

    with right_col:
        with st.container(border=True):
            selected_id = st.session_state.get("selected_project_id")
            valid_ids = {p["project_id"] for p in projects}
            if projects and selected_id not in valid_ids:
                selected_id = projects[0]["project_id"]
                st.session_state["selected_project_id"] = selected_id

            st.markdown("**Agent Availability & Latest Status**")
            if selected_id is None:
                st.info("No project selected yet.")
            else:
                st.caption(f"Showing latest state for Project #{selected_id}")
                selected_tasks = get_tasks_for_project(selected_id)
                latest_rows, _ = parse_latest_agent_rows(selected_tasks)
                descriptions = {
                    "Planner": "Decomposes goals into ordered tasks",
                    "Researcher": "Retrieves topic-matched KB citations",
                    "Reviewer": "Audits deliverables and citations",
                }
                render_agent_cards_html(latest_rows, descriptions)
                st.write("")
                btn_cols = st.columns(3)
                for col, agent_name in zip(btn_cols, ("Planner", "Researcher", "Reviewer")):
                    if col.button(f"Inspect {agent_name}", key=f"cc_inspect_{agent_name}", width="stretch"):
                        st.session_state["selected_agent"] = agent_name
                        st.session_state["active_page"] = "Agent Workspace"
                        st.rerun()

    st.write("")

    # Row 3: Project Overview Table + Recent Workflow Runs & Activity Timeline
    ov_col, act_col = st.columns([1.25, 1])

    with ov_col:
        with st.container(border=True):
            st.markdown("**Project Overview**")
            if not projects:
                st.info("No projects in the database yet.")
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
                        for p in projects[:8]
                    ],
                    width="stretch",
                    hide_index=True,
                )

    with act_col:
        with st.container(border=True):
            st.markdown("**Recent Workflow Runs**")
            if not recent_runs:
                st.info("No saved workflow results yet.")
            else:
                recent_runs_sorted = sorted(recent_runs, key=lambda r: r["result_id"], reverse=True)
                items_html = []
                for run in recent_runs_sorted[:4]:
                    items_html.append(
                        '<div class="timeline-item">'
                        '<div class="timeline-dot"></div>'
                        '<div style="flex:1;min-width:0;">'
                        f'<div style="display:flex;justify-content:space-between;gap:8px;align-items:center;">'
                        f'<strong style="font-size:0.86rem;">#{run["project_id"]} · {html.escape(run["topic"])}</strong>'
                        + status_badge_html(run["status"])
                        + "</div>"
                        f'<div style="font-size:0.76rem;color:#929BAA;margin-top:2px;">{html.escape(run["student_name"])} · {html.escape(run["created_at"])}</div>'
                        "</div></div>"
                    )
                st.markdown("".join(items_html), unsafe_allow_html=True)

        st.write("")
        with st.container(border=True):
            st.markdown("**Recent Activity Timeline**")
            if not recent_messages:
                st.info("No agent messages logged yet.")
            else:
                recent_sorted = sorted(recent_messages, key=lambda m: m["message_id"], reverse=True)
                msg_html = []
                for msg in recent_sorted[:5]:
                    msg_html.append(
                        '<div class="timeline-item">'
                        '<div class="timeline-dot"></div>'
                        '<div style="flex:1;min-width:0;">'
                        f'<div style="font-size:0.8rem;color:#F3F5F8;"><strong>#{msg["project_id"]} · {html.escape(msg["from_agent"])} → {html.escape(msg["to_agent"])}</strong></div>'
                        f'<div style="font-size:0.78rem;color:#929BAA;margin-top:2px;">{html.escape(msg["message_content"][:115])}</div>'
                        "</div></div>"
                    )
                st.markdown("".join(msg_html), unsafe_allow_html=True)
