"""Page 4: Workflow Runs — Execute Planner -> Researcher -> Reviewer and inspect live trace."""

from __future__ import annotations

import streamlit as st

from agents.llm_client import get_max_steps
from database.db import (
    PROJECT_STATUS_COMPLETED,
    PROJECT_STATUS_FAILED,
    PROJECT_STATUS_NEEDS_REVISION,
    PROJECT_STATUS_STOPPED_STEP_LIMIT,
    get_messages,
    get_result,
    get_tasks_for_project,
)
from orchestrator.workflow import run_project
from ui.helpers import (
    parse_latest_agent_rows,
    render_kpi_grid,
    render_workflow_stepper_html,
    select_active_project,
)
from ui.styles import render_page_header, status_badge_html


def _render_status_banner(report: dict) -> None:
    """Display the colour-coded workflow status banner for a completed run."""
    status = report.get("final_status", "")
    message = report.get("message", "Workflow finished.")

    if status == PROJECT_STATUS_COMPLETED:
        st.success(message)
    elif status == PROJECT_STATUS_NEEDS_REVISION:
        st.warning(message)
    elif status == PROJECT_STATUS_STOPPED_STEP_LIMIT:
        st.warning("Workflow stopped: maximum step limit reached before completion.")
    elif status == PROJECT_STATUS_FAILED:
        st.error(message)
    else:
        st.info(message)


def render() -> None:
    """Render the Workflow Runs execution and monitoring interface."""
    render_page_header(
        "Workflow Runs",
        "Execute the synchronous Orchestrator pipeline (Planner -> Researcher -> Reviewer) and inspect traces.",
    )

    project = select_active_project("Select Project to Run", key="workflow_project_select")
    if project is None:
        st.info("No projects available yet. Create one on the Projects page first.")
        return

    pid = project["project_id"]
    default_max_steps = get_max_steps()

    with st.container(border=True):
        st.markdown(f"**Selected Project #{pid}** &nbsp; " + status_badge_html(project["status"]), unsafe_allow_html=True)
        st.write(f"**Expected Outcome:** {project['expected_outcome']}")

        opt_col1, opt_col2 = st.columns([2.2, 1])
        extra_doc = opt_col1.text_area(
            "Optional Approved Input Document",
            placeholder="Paste optional approved reference notes if the local knowledge base lacks this topic...",
            height=80,
            key="wf_extra_doc_input",
        )
        max_steps_choice = opt_col2.number_input(
            "Max Steps for This Run",
            min_value=1,
            max_value=max(20, default_max_steps),
            value=default_max_steps,
            step=1,
            help="Defaults to MAX_STEPS from environment variables (6). Set to 4 to test the step-limit stop.",
            key="wf_max_steps_input",
        )

        if st.button("Run Workflow", type="primary", key="wf_run_button"):
            try:
                override_steps = None if int(max_steps_choice) == default_max_steps else int(max_steps_choice)
                with st.spinner("Executing Planner -> Researcher -> Reviewer synchronously..."):
                    report = run_project(
                        pid,
                        max_steps=override_steps,
                        extra_document=extra_doc.strip() or None,
                    )
                st.session_state["last_run_report"] = report
                st.toast(f"Workflow finished: {report['final_status']}")
                st.rerun()
            except Exception as exc:
                st.error(f"Workflow execution failed: {exc}")

    tasks = get_tasks_for_project(pid)
    messages = get_messages(pid)
    result = get_result(pid)
    latest_rows, latest_json = parse_latest_agent_rows(tasks)

    saved_report = st.session_state.get("last_run_report")
    if saved_report and saved_report.get("project_id") == pid:
        _render_status_banner(saved_report)
        steps_used = saved_report.get("step_count", len(tasks))
        max_steps_used = saved_report.get("max_steps", default_max_steps)
        revisions_used = saved_report.get("revision_count", 0)
        steps_log = saved_report.get("steps_log", [])
    else:
        steps_used = len(tasks)
        max_steps_used = default_max_steps
        planner_runs = sum(1 for t in tasks if t["agent_name"] == "Planner")
        revisions_used = max(0, planner_runs - 1)
        steps_log = [
            f"Step {i}: [{t['agent_name']}] ({t['task_status']}) {t['task_description']}"
            for i, t in enumerate(tasks, start=1)
        ]

    st.write("")
    render_kpi_grid(
        [
            ("Steps Used / Max", f"{steps_used} / {max_steps_used}", "Orchestrator step cap"),
            ("Revisions Used", revisions_used, "Bounded max = 1"),
            ("Workflow Status", project["status"].replace("_", " ").title(), "Persisted in SQLite"),
            ("Logged Handoffs", len(messages), "Rows in agent_messages"),
        ]
    )

    with st.container(border=True):
        st.markdown("**Workflow Sequence: Planner → Researcher → Reviewer**")
        st.write("")
        render_workflow_stepper_html(latest_rows)

    res_json = latest_json.get("Researcher")
    if res_json and res_json.get("status") == "missing":
        st.warning(f"Missing Research Sources: {res_json.get('missing_reason', 'No local KB matches found.')}")

    for ft in [t for t in tasks if t["task_status"] == "failed"]:
        st.error(f"Workflow Error ({ft['agent_name']}): {ft['output'] or 'Task failed.'}")

    st.write("")
    with st.container(border=True):
        tab_logs, tab_msgs, tab_outcome = st.tabs(
            ["Execution Logs", "Agent Messages", "Reviewer Verdict & Final Result"]
        )

        with tab_logs:
            if not steps_log:
                st.info("No execution logs yet. Click 'Run Workflow' above to start.")
            else:
                st.code("\n".join(steps_log), language="text")

        with tab_msgs:
            if not messages:
                st.info("No agent messages logged yet for this project.")
            else:
                st.dataframe(
                    [
                        {
                            "#": idx,
                            "From": m["from_agent"],
                            "To": m["to_agent"],
                            "Message": m["message_content"],
                            "Time": m["created_at"],
                        }
                        for idx, m in enumerate(messages, start=1)
                    ],
                    width="stretch",
                    hide_index=True,
                )

        with tab_outcome:
            rev_json = latest_json.get("Reviewer")
            if rev_json:
                verdict = str(rev_json.get("verdict", "needs_improvement"))
                st.markdown("**Reviewer Verdict:** " + status_badge_html(verdict), unsafe_allow_html=True)
                st.write(rev_json.get("feedback", ""))

            if result is None:
                st.info("No final project result stored yet.")
            else:
                st.markdown("**Final Project Result**")
                st.code(result["final_plan"], language=None, wrap_lines=True)
