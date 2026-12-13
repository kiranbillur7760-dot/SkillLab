"""Page 3: Agent Workspace — Inspect Planner, Researcher, and Reviewer separately."""

from __future__ import annotations

import streamlit as st

from database.db import get_messages, get_tasks_for_project
from ui.helpers import (
    parse_latest_agent_rows,
    render_agent_cards_html,
    select_active_project,
    summarize_agent_output,
)
from ui.styles import render_page_header, status_badge_html

AGENT_DESCRIPTIONS = {
    "Planner": "Breaks the student's topic and event goal into research, preparation, and review tasks.",
    "Researcher": "Searches local knowledge_base JSON files by topic only and returns cited notes.",
    "Reviewer": "Checks expected outcome coverage, task actionability, and source references.",
}


def _render_latest_output(agent_name: str, parsed_json: dict | None, raw_row: dict | None) -> None:
    """Display the selected agent's latest output in a clean readable layout."""
    if raw_row is None:
        st.info(f"No {agent_name} execution recorded yet for this project.")
        return

    if parsed_json is None:
        st.code(raw_row.get("output") or "No output recorded.", language="text")
        return

    if agent_name == "Planner":
        st.write(parsed_json.get("summary", ""))
        tasks = parsed_json.get("tasks", [])
        if tasks:
            st.dataframe(
                [
                    {
                        "Category": str(t.get("category", "")).upper(),
                        "Priority": str(t.get("priority", "")).upper(),
                        "Description": t.get("description", ""),
                    }
                    for t in tasks
                ],
                width="stretch",
                hide_index=True,
            )
    elif agent_name == "Researcher":
        if parsed_json.get("status") == "missing":
            st.warning(f"Research Gap: {parsed_json.get('missing_reason', 'No matching sources found.')}")
        else:
            st.markdown("**Research Notes**")
            for note in parsed_json.get("notes", []):
                st.write(f"- {note}")
            st.markdown("**Source References**")
            for src in parsed_json.get("sources", []):
                st.write(f"- **[{src.get('doc_id', 'KB')}]** {src.get('title', '')} — *{src.get('location', '')}*")
    elif agent_name == "Reviewer":
        verdict = str(parsed_json.get("verdict", "needs_improvement"))
        st.markdown("**Verdict:** " + status_badge_html(verdict), unsafe_allow_html=True)
        st.write(parsed_json.get("feedback", ""))
        checks = parsed_json.get("checks", {})
        for key, label in (
            ("covers_goal", "Covers expected outcome"),
            ("has_actionable_tasks", "Has actionable tasks"),
            ("has_source_references", "Includes source references"),
        ):
            passed = bool(checks.get(key))
            badge = status_badge_html("passed" if passed else "failed", "Passed" if passed else "Failed")
            st.markdown(f"{badge} &nbsp; {label}", unsafe_allow_html=True)


def render() -> None:
    """Render the Agent Workspace showing Planner, Researcher, and Reviewer details."""
    render_page_header(
        "Agent Workspace",
        "Inspect each specialized AI agent's status, current task, output, and communication history.",
    )

    project = select_active_project("Select Project", key="agent_workspace_project_select")
    if project is None:
        st.info("No projects available. Create a project on the Projects page first.")
        return

    tasks = get_tasks_for_project(project["project_id"])
    messages = get_messages(project["project_id"])
    latest_rows, latest_json = parse_latest_agent_rows(tasks)

    selected_agent = st.session_state.get("selected_agent", "Planner")
    if selected_agent not in AGENT_DESCRIPTIONS:
        selected_agent = "Planner"

    # Equal-height agent overview cards + synchronized selector buttons
    render_agent_cards_html(latest_rows, AGENT_DESCRIPTIONS)
    st.write("")
    btn_cols = st.columns(3)
    for col, agent_name in zip(btn_cols, ("Planner", "Researcher", "Reviewer")):
        is_selected = agent_name == selected_agent
        if col.button(
            f"Viewing {agent_name}" if is_selected else f"Select {agent_name}",
            type="primary" if is_selected else "secondary",
            key=f"aw_select_{agent_name}",
            width="stretch",
        ):
            st.session_state["selected_agent"] = agent_name
            st.rerun()

    st.write("")

    active_row = latest_rows[selected_agent]
    active_json = latest_json[selected_agent]
    summary_text = summarize_agent_output(selected_agent, active_row)

    left_col, right_col = st.columns([1.15, 1])

    with left_col:
        with st.container(border=True):
            st.markdown(f"**{selected_agent} — Latest Output**")
            st.info(f"Activity Summary: {summary_text}")
            _render_latest_output(selected_agent, active_json, active_row)

    with right_col:
        with st.container(border=True):
            st.markdown(f"**{selected_agent} — Task History**")
            agent_tasks = [t for t in tasks if t["agent_name"] == selected_agent]
            if not agent_tasks:
                st.info(f"No task history for {selected_agent} yet.")
            else:
                st.dataframe(
                    [
                        {
                            "ID": t["task_id"],
                            "Status": t["task_status"],
                            "Task": t["task_description"],
                        }
                        for t in agent_tasks
                    ],
                    width="stretch",
                    hide_index=True,
                )

        st.write("")
        with st.container(border=True):
            st.markdown(f"**{selected_agent} — Communication History**")
            agent_msgs = [
                m
                for m in messages
                if m["from_agent"] == selected_agent or m["to_agent"] == selected_agent
            ]
            if not agent_msgs:
                st.info(f"No messages involving {selected_agent} yet.")
            else:
                st.dataframe(
                    [
                        {
                            "From": m["from_agent"],
                            "To": m["to_agent"],
                            "Message": m["message_content"],
                            "Time": m["created_at"],
                        }
                        for m in agent_msgs
                    ],
                    width="stretch",
                    hide_index=True,
                )
