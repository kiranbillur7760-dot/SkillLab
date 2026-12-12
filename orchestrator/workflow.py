"""Orchestrator workflow: manages shared state, step limits, handoffs, and retries."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from agents.llm_client import get_max_steps, get_mode
from agents.planner import run_planner
from agents.researcher import run_researcher
from agents.reviewer import run_reviewer
from database.db import (
    DEFAULT_DB_PATH,
    PROJECT_STATUS_COMPLETED,
    PROJECT_STATUS_FAILED,
    PROJECT_STATUS_IN_PROGRESS,
    PROJECT_STATUS_NEEDS_REVISION,
    PROJECT_STATUS_STOPPED_STEP_LIMIT,
    TASK_STATUS_COMPLETED,
    TASK_STATUS_FAILED,
    TASK_STATUS_MISSING_INFO,
    TASK_STATUS_NEEDS_IMPROVEMENT,
    TASK_STATUS_PENDING,
    add_message,
    add_task,
    clear_project_run_data,
    get_project,
    save_result,
    update_project_status,
    update_task,
)


def build_draft_plan(
    plan_data: dict[str, Any], research_data: dict[str, Any]
) -> dict[str, Any]:
    """
    Combine Planner tasks and Researcher findings into the structured draft_plan
    expected by the Reviewer agent. (Internal Orchestrator step; not counted as an agent step.)
    """
    return {
        "summary": plan_data.get("summary", ""),
        "tasks": plan_data.get("tasks", []),
        "research": research_data,
    }


def format_final_plan(
    project: dict[str, Any], draft_plan: dict[str, Any] | None
) -> str:
    """
    Format the combined plan (summary, tasks grouped by category, and research notes
    with citations or a Research Gap warning) as readable text for project_results.
    """
    lines: list[str] = [
        f"Project: {project['event_name']} - {project['topic']}",
        f"Student: {project['student_name']}",
        f"Expected Outcome: {project['expected_outcome']}",
        "",
    ]

    if not draft_plan:
        lines.append("No draft plan was assembled before execution stopped.")
        return "\n".join(lines)

    summary = str(draft_plan.get("summary", "")).strip()
    if summary:
        lines.append(f"Summary: {summary}")
        lines.append("")

    # Group tasks cleanly in fixed category order.
    tasks = draft_plan.get("tasks", [])
    lines.append("Preparation Plan:")
    for category in ("research", "preparation", "review"):
        cat_tasks = [t for t in tasks if t.get("category") == category]
        if not cat_tasks:
            continue
        lines.append(f"  [{category.upper()}]")
        for idx, task in enumerate(cat_tasks, start=1):
            priority = task.get("priority", "medium")
            desc = task.get("description", "")
            lines.append(f"    {idx}. ({priority}) {desc}")
    lines.append("")

    # Research notes and citations, or explicit Research Gap warning.
    research = draft_plan.get("research") or {}
    lines.append("Research Notes & Sources:")
    if research.get("status") == "found" and research.get("notes"):
        for note in research.get("notes", []):
            lines.append(f"  - {note}")
        lines.append("Sources:")
        for src in research.get("sources", []):
            doc_id = src.get("doc_id", "KB")
            title = src.get("title", "Untitled")
            location = src.get("location", "Local KB")
            lines.append(f"  * [{doc_id}] {title} ({location})")
    else:
        reason = research.get(
            "missing_reason",
            "No matching local knowledge base sources were found for this topic.",
        )
        lines.append(f"  Research Gap: {reason}")

    return "\n".join(lines)


def _clean_error_message(agent_name: str, exc: Exception) -> str:
    """Create a concise single-line failure message with no stack trace."""
    detail = " ".join(str(exc).strip().split())
    if not detail:
        detail = "Unexpected error during execution."
    return f"{agent_name} failed ({type(exc).__name__}): {detail}"


def _build_report(state: dict[str, Any], final_status: str, message: str) -> dict[str, Any]:
    """Build the standard Orchestrator return dictionary."""
    return {
        "project_id": state["project_id"],
        "final_status": final_status,
        "step_count": state["step_count"],
        "max_steps": state["max_steps"],
        "revision_count": state["revision_count"],
        "steps_log": state["steps_log"],
        "message": message,
    }


def _handle_step_limit(
    project: dict[str, Any],
    state: dict[str, Any],
    db_path: str | Path,
) -> dict[str, Any]:
    """
    Halt execution cleanly when step_count >= max_steps, persist partial results,
    record an Orchestrator -> System warning, and set status to stopped_step_limit.
    """
    project_id = state["project_id"]
    warning_msg = (
        f"Stopped: maximum step limit ({state['max_steps']}) reached "
        f"after {state['step_count']} step(s)."
    )
    add_message(project_id, "Orchestrator", "System", warning_msg, db_path=db_path)

    # Assemble the most recent available draft/plan for saving.
    latest_draft = state["draft_plan"]
    if latest_draft is None and state["plan_data"] is not None:
        latest_draft = build_draft_plan(
            state["plan_data"],
            state["research_data"] or {"status": "missing", "notes": [], "sources": []},
        )

    final_plan_text = format_final_plan(project, latest_draft)
    feedback_text = (
        state["review_data"]["feedback"]
        if state["review_data"]
        else "Workflow stopped before a review completed."
    )
    feedback_with_limit = f"{feedback_text} ({warning_msg})"

    save_result(project_id, final_plan_text, feedback_with_limit, db_path=db_path)
    update_project_status(project_id, PROJECT_STATUS_STOPPED_STEP_LIMIT, db_path=db_path)
    state["steps_log"].append(warning_msg)

    return _build_report(state, PROJECT_STATUS_STOPPED_STEP_LIMIT, warning_msg)


def _execute_agent_step(
    project: dict[str, Any],
    state: dict[str, Any],
    agent_name: str,
    task_description: str,
    handoff_message: str,
    agent_fn: Any,
    db_path: str | Path,
) -> tuple[bool, dict[str, Any]]:
    """
    Check the step limit, log the Orchestrator handoff, execute one agent safely,
    and record both agent_tasks and the return message in agent_messages.

    Returns:
        (True, agent_output_dict) on success, or (False, final_report_dict) on stop/failure.
    """
    project_id = state["project_id"]

    # Mandatory guard BEFORE every agent invocation.
    if state["step_count"] >= state["max_steps"]:
        return False, _handle_step_limit(project, state, db_path)

    add_message(project_id, "Orchestrator", agent_name, handoff_message, db_path=db_path)
    task_id = add_task(
        project_id,
        agent_name,
        task_description,
        task_status=TASK_STATUS_PENDING,
        output="",
        db_path=db_path,
    )
    state["step_count"] += 1

    try:
        output_data = agent_fn()
    except Exception as exc:
        clean_err = _clean_error_message(agent_name, exc)
        state["errors"].append(clean_err)
        update_task(task_id, TASK_STATUS_FAILED, output=clean_err, db_path=db_path)
        add_message(project_id, agent_name, "Orchestrator", clean_err, db_path=db_path)
        update_project_status(project_id, PROJECT_STATUS_FAILED, db_path=db_path)
        state["steps_log"].append(f"Step {state['step_count']} [{agent_name}]: {clean_err}")
        return False, _build_report(state, PROJECT_STATUS_FAILED, clean_err)

    # Determine the agreed task_status and short return message per agent.
    if agent_name == "Planner":
        task_status = TASK_STATUS_COMPLETED
        reply_msg = f"Created {len(output_data.get('tasks', []))} preparation task(s)."
    elif agent_name == "Researcher":
        if output_data.get("status") == "found":
            task_status = TASK_STATUS_COMPLETED
            reply_msg = (
                f"Research found: {len(output_data.get('sources', []))} source reference(s) "
                "and concise notes ready."
            )
        else:
            task_status = TASK_STATUS_MISSING_INFO
            reply_msg = output_data.get(
                "missing_reason", "Research missing: no matching KB sources found."
            )
    elif agent_name == "Reviewer":
        verdict = output_data.get("verdict", "needs_improvement")
        if verdict == "approved":
            task_status = TASK_STATUS_COMPLETED
            reply_msg = "Verdict: approved. Plan covers goal, tasks are actionable, and sources are cited."
        else:
            task_status = TASK_STATUS_NEEDS_IMPROVEMENT
            reply_msg = f"Verdict: needs_improvement. {output_data.get('feedback', '')}"
    else:
        task_status = TASK_STATUS_COMPLETED
        reply_msg = "Completed step."

    serialized_output = json.dumps(output_data, indent=2, ensure_ascii=False)
    update_task(task_id, task_status, output=serialized_output, db_path=db_path)
    add_message(project_id, agent_name, "Orchestrator", reply_msg, db_path=db_path)
    state["steps_log"].append(f"Step {state['step_count']} [{agent_name}]: {reply_msg}")
    return True, output_data


def run_project(
    project_id: int,
    max_steps: int | None = None,
    extra_document: str | None = None,
    db_path: str | Path = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    """
    Execute the multi-agent Campus Companion workflow for one project_id.

    Coordinates Planner -> Researcher -> internal draft combine -> Reviewer,
    supporting at most one bounded revision loop when Reviewer requests changes
    and research sources exist.
    """
    project = get_project(project_id, db_path=db_path)
    if project is None:
        return {
            "project_id": project_id,
            "final_status": PROJECT_STATUS_FAILED,
            "step_count": 0,
            "max_steps": max_steps if max_steps is not None else get_max_steps(),
            "revision_count": 0,
            "steps_log": [],
            "message": f"Project with project_id={project_id} was not found.",
        }

    if max_steps is None:
        effective_max_steps = get_max_steps()
    else:
        if not isinstance(max_steps, int) or max_steps <= 0:
            raise ValueError("max_steps must be a positive integer.")
        effective_max_steps = max_steps

    # Shared state maintained across all agent handoffs.
    state: dict[str, Any] = {
        "project_id": project["project_id"],
        "student_name": project["student_name"],
        "event_name": project["event_name"],
        "topic": project["topic"],
        "expected_outcome": project["expected_outcome"],
        "step_count": 0,
        "max_steps": effective_max_steps,
        "revision_count": 0,
        "max_revisions": 1,
        "mode": get_mode(),
        "plan_data": None,
        "research_data": None,
        "draft_plan": None,
        "review_data": None,
        "errors": [],
        "steps_log": [],
    }

    # Clear prior run rows so re-running the same project never duplicates history.
    clear_project_run_data(project_id, db_path=db_path)
    update_project_status(project_id, PROJECT_STATUS_IN_PROGRESS, db_path=db_path)

    # --- PASS 1: Planner -> Researcher -> Combine -> Reviewer ---
    ok, result = _execute_agent_step(
        project,
        state,
        "Planner",
        f"Generate initial preparation tasks for '{project['topic']}'.",
        f"Create initial research, preparation, and review tasks for '{project['topic']}'.",
        lambda: run_planner(project),
        db_path,
    )
    if not ok:
        return result
    state["plan_data"] = result

    research_tasks = [
        t for t in state["plan_data"]["tasks"] if t.get("category") == "research"
    ]
    ok, result = _execute_agent_step(
        project,
        state,
        "Researcher",
        f"Collect grounded notes and sources for '{project['topic']}'.",
        f"Search the local knowledge base for topic '{project['topic']}'.",
        lambda: run_researcher(project, research_tasks, extra_document=extra_document),
        db_path,
    )
    if not ok:
        return result
    state["research_data"] = result

    # Internal combine step (does NOT increment step_count).
    state["draft_plan"] = build_draft_plan(state["plan_data"], state["research_data"])

    ok, result = _execute_agent_step(
        project,
        state,
        "Reviewer",
        "Evaluate Pass 1 draft plan for goal coverage, actionability, and citations.",
        "Review the Pass 1 combined draft plan against the expected outcome and sources.",
        lambda: run_reviewer(project, state["draft_plan"]),
        db_path,
    )
    if not ok:
        return result
    state["review_data"] = result

    # --- Decision after Pass 1 ---
    if state["review_data"]["verdict"] == "approved":
        final_plan = format_final_plan(project, state["draft_plan"])
        save_result(project_id, final_plan, state["review_data"]["feedback"], db_path=db_path)
        update_project_status(project_id, PROJECT_STATUS_COMPLETED, db_path=db_path)
        return _build_report(
            state,
            PROJECT_STATUS_COMPLETED,
            f"Completed in {state['step_count']} step(s): Reviewer approved the plan on Pass 1.",
        )

    if state["research_data"]["status"] == "missing":
        skip_msg = (
            "Skipped revision loop: research sources are missing in the local knowledge base. "
            "Upload or paste an approved input document before re-running."
        )
        add_message(project_id, "Orchestrator", "System", skip_msg, db_path=db_path)
        state["steps_log"].append(skip_msg)
        final_plan = format_final_plan(project, state["draft_plan"])
        save_result(project_id, final_plan, state["review_data"]["feedback"], db_path=db_path)
        update_project_status(project_id, PROJECT_STATUS_NEEDS_REVISION, db_path=db_path)
        return _build_report(
            state,
            PROJECT_STATUS_NEEDS_REVISION,
            f"Needs revision after {state['step_count']} step(s): {skip_msg}",
        )

    # --- PASS 2: Bounded Revision Loop (max 1 revision) ---
    if state["revision_count"] < state["max_revisions"]:
        state["revision_count"] += 1
        feedback_for_planner = state["review_data"]["feedback"]
        changes_for_planner = state["review_data"].get("requested_changes", [])

        ok, result = _execute_agent_step(
            project,
            state,
            "Planner",
            "Revise preparation tasks using Reviewer feedback.",
            f"Revise plan to address Reviewer feedback: {feedback_for_planner}",
            lambda: run_planner(
                project,
                reviewer_feedback=feedback_for_planner,
                requested_changes=changes_for_planner,
            ),
            db_path,
        )
        if not ok:
            return result
        state["plan_data"] = result

        research_tasks_2 = [
            t for t in state["plan_data"]["tasks"] if t.get("category") == "research"
        ]
        ok, result = _execute_agent_step(
            project,
            state,
            "Researcher",
            "Re-verify grounded notes and sources for the revised plan.",
            f"Re-check local knowledge base notes for revised tasks on '{project['topic']}'.",
            lambda: run_researcher(project, research_tasks_2, extra_document=extra_document),
            db_path,
        )
        if not ok:
            return result
        state["research_data"] = result

        # Internal combine step (does NOT increment step_count).
        state["draft_plan"] = build_draft_plan(state["plan_data"], state["research_data"])

        ok, result = _execute_agent_step(
            project,
            state,
            "Reviewer",
            "Evaluate Pass 2 revised draft plan.",
            "Re-evaluate the revised draft plan against all quality criteria.",
            lambda: run_reviewer(project, state["draft_plan"]),
            db_path,
        )
        if not ok:
            return result
        state["review_data"] = result

    final_plan = format_final_plan(project, state["draft_plan"])
    save_result(project_id, final_plan, state["review_data"]["feedback"], db_path=db_path)

    if state["review_data"]["verdict"] == "approved":
        update_project_status(project_id, PROJECT_STATUS_COMPLETED, db_path=db_path)
        return _build_report(
            state,
            PROJECT_STATUS_COMPLETED,
            (
                f"Completed in {state['step_count']} step(s) after "
                f"{state['revision_count']} revision: Reviewer approved the revised plan."
            ),
        )

    update_project_status(project_id, PROJECT_STATUS_NEEDS_REVISION, db_path=db_path)
    return _build_report(
        state,
        PROJECT_STATUS_NEEDS_REVISION,
        (
            f"Needs revision after {state['step_count']} step(s) and "
            f"{state['revision_count']} revision: {state['review_data']['feedback']}"
        ),
    )
