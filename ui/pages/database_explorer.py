"""Page 7: Database Explorer — Read-only SQLite inspector for all 4 tables."""

from __future__ import annotations

import streamlit as st

from database.db import (
    get_messages,
    get_result,
    get_tasks_for_project,
    list_projects,
)
from ui.styles import render_page_header


def render() -> None:
    """Render searchable read-only views of projects, agent_tasks, agent_messages, and project_results."""
    render_page_header(
        "Database Explorer",
        "Inspect real SQLite records stored in campus_companion.db.",
    )

    projects = list_projects()
    all_tasks: list[dict] = []
    all_messages: list[dict] = []
    all_results: list[dict] = []

    for proj in projects:
        pid = proj["project_id"]
        all_tasks.extend(get_tasks_for_project(pid))
        all_messages.extend(get_messages(pid))
        res = get_result(pid)
        if res is not None:
            all_results.append(res)

    with st.container(border=True):
        search_query = st.text_input(
            "Filter Records Across Tables",
            placeholder="Search by student, project ID, agent name, status, or message text...",
            key="db_explorer_search",
        ).strip().lower()

        def _matches(row: dict) -> bool:
            if not search_query:
                return True
            return search_query in " ".join(str(v) for v in row.values()).lower()

        tab_proj, tab_tasks, tab_msgs, tab_res = st.tabs(
            [
                f"projects ({len(projects)})",
                f"agent_tasks ({len(all_tasks)})",
                f"agent_messages ({len(all_messages)})",
                f"project_results ({len(all_results)})",
            ]
        )

        with tab_proj:
            rows = [r for r in projects if _matches(r)]
            if not rows:
                st.info("No matching rows in projects.")
            else:
                st.dataframe(rows, width="stretch", hide_index=True)

        with tab_tasks:
            rows = [
                {
                    "task_id": r["task_id"],
                    "project_id": r["project_id"],
                    "agent_name": r["agent_name"],
                    "task_description": r["task_description"],
                    "task_status": r["task_status"],
                    "output": (r["output"] or "")[:200],
                }
                for r in all_tasks
                if _matches(r)
            ]
            if not rows:
                st.info("No matching rows in agent_tasks.")
            else:
                st.dataframe(rows, width="stretch", hide_index=True)

        with tab_msgs:
            rows = [r for r in sorted(all_messages, key=lambda m: m["message_id"], reverse=True) if _matches(r)]
            if not rows:
                st.info("No matching rows in agent_messages.")
            else:
                st.dataframe(rows, width="stretch", hide_index=True)

        with tab_res:
            rows = [
                {
                    "result_id": r["result_id"],
                    "project_id": r["project_id"],
                    "reviewer_feedback": r["reviewer_feedback"],
                    "final_plan": r["final_plan"][:250],
                    "created_at": r["created_at"],
                }
                for r in all_results
                if _matches(r)
            ]
            if not rows:
                st.info("No matching rows in project_results.")
            else:
                st.dataframe(rows, width="stretch", hide_index=True)
