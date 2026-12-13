"""Orchestrator: coordinates Planner, Researcher, and Reviewer with shared state."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from agents.llm_client import get_max_steps, get_mode
from agents.planner import run_planner
from agents.researcher import DEFAULT_KB_DIR, run_researcher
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
    add_message,
    add_task,
    clear_project_execution_data,
    get_project,
    init_db,
    save_result,
    update_project_status,
)


def _format_final_plan(state: dict[str, Any]) -> str:
    """Combine shared-state outputs from all agents into a structured Markdown plan."""
    project = state["project"]
    plan = state.get("plan") or {}
    research = state.get("research") or {}
    review = state.get("review") or {}

    lines: list[str] = [
        f"# Campus Preparation Plan: {project['topic']}",
        "",
        f"- **Student:** {project['student_name']}",
        f"- **Event:** {project['event_name']}",
        f"- **Expected Outcome:** {project['expected_outcome']}",
        f"- **Execution Mode:** {state['mode'].upper()}",
        f"- **Workflow Status:** {state['final_status']}",
        f"- **Steps Executed:** {state['steps_used']} / {state['max_steps']}",
        "",
    ]

    if plan.get("summary"):
        lines.extend(["## 1. Plan Summary", plan["summary"], ""])

    tasks = plan.get("tasks", [])
    if tasks:
        lines.append("## 2. Actionable Preparation Checklist")
        for category_key, heading in (
            ("research", "Research Tasks"),
            ("preparation", "Preparation Tasks"),
            ("review", "Review Tasks"),
        ):
            cat_tasks = [t for t in tasks if t.get("category") == category_key]
            if cat_tasks:
                lines.append(f"### {heading}")
                for task in cat_tasks:
                    priority = str(task.get("priority", "medium")).upper()
                    lines.append(f"- [ ] [{priority}] {task.get('description', '')}")
                lines.append("")

    lines.append("## 3. Research Notes & Source References")
    if research.get("status") == "found":
        for note in research.get("notes", []):
            lines.append(f"- {note}")
        lines.append("")
        lines.append("### Grounded Sources")
        for src in research.get("sources", []):
            doc_id = src.get("doc_id", "SOURCE")
            title = src.get("title", "Untitled")
            location = src.get("location", "Local KB")
            lines.append(f"- **{doc_id}** — {title} (*{location}*)")
        lines.append("")
    elif research:
        missing_reason = research.get(
            "missing_reason",
            "No matching local knowledge base documents were found.",
        )
        lines.extend(
            [
                f"> **Missing Research Information:** {missing_reason}",
                "",
            ]
        )
    else:
        lines.extend(["> Research step was not completed.", ""])

    lines.append("## 4. Reviewer Quality Check")
    if review:
        checks = review.get("checks", {})
        lines.extend(
            [
                f"- **Verdict:** `{review.get('verdict', 'unknown')}`",
                f"- **Covers Expected Goal:** {'Yes' if checks.get('covers_goal') else 'No'}",
                f"- **Actionable Tasks:** {'Yes' if checks.get('has_actionable_tasks') else 'No'}",
                f"- **Source References Present:** {'Yes' if checks.get('has_source_references') else 'No'}",
                f"- **Feedback:** {review.get('feedback', '')}",
            ]
        )
        requested = review.get("requested_changes", [])
        if requested:
            lines.append("- **Requested Changes:**")
            for change in requested:
                lines.append(f"  - {change}")
        lines.append("")
    else:
        lines.extend(["> Reviewer step was not completed.", ""])

    if state.get("error"):
        lines.extend(["## 5. Error / Stop Notice", state["error"], ""])

    return "\n".join(lines).strip()


def _record_planner_tasks(
    project_id: int,
    pass_number: int,
    plan: dict[str, Any],
    db_path: str | Path,
) -> None:
    """Persist each planned task from the Planner into agent_tasks."""
    for task in plan.get("tasks", []):
        category = str(task.get("category", "preparation")).strip()
        priority = str(task.get("priority", "medium")).strip()
        description = str(task.get("description", "")).strip()
        add_task(
            project_id=project_id,
            agent_name="Planner",
            task_description=f"[Pass {pass_number} | {category} | {priority}] {description}",
            task_status=TASK_STATUS_COMPLETED,
            output=f"Planned in Pass {pass_number}: {plan.get('summary', '')}",
            db_path=db_path,
        )


def _stop_for_step_limit(
    state: dict[str, Any],
    next_agent: str,
    db_path: str | Path,
) -> dict[str, Any]:
    """Handle graceful termination when max_steps is reached."""
    project_id = state["project"]["project_id"]
    max_steps = state["max_steps"]
    steps_used = state["steps_used"]

    reason = (
        f"Workflow stopped before executing {next_agent}: reached step limit "
        f"({steps_used}/{max_steps} steps used)."
    )
    state["final_status"] = PROJECT_STATUS_STOPPED_STEP_LIMIT
    state["error"] = reason

    add_task(
        project_id=project_id,
        agent_name="Orchestrator",
        task_description=f"Enforce step limit before {next_agent} (Pass {state['pass_number']})",
        task_status=TASK_STATUS_FAILED,
        output=reason,
        db_path=db_path,
    )
    add_message(
        project_id=project_id,
        from_agent="Orchestrator",
        to_agent="User",
        message_content=reason,
        db_path=db_path,
    )

    update_project_status(project_id, PROJECT_STATUS_STOPPED_STEP_LIMIT, db_path=db_path)
    final_plan = _format_final_plan(state)
    state["final_plan"] = final_plan

    reviewer_feedback = (
        state["review"]["feedback"]
        if state.get("review")
        else f"Stopped due to step limit ({steps_used}/{max_steps} steps)."
    )
    save_result(
        project_id=project_id,
        final_plan=final_plan,
        reviewer_feedback=reviewer_feedback,
        db_path=db_path,
    )
    state["project"] = get_project(project_id, db_path=db_path)
    return state


def run_project_workflow(
    project_id: int,
    extra_document: str | None = None,
    max_steps: int | None = None,
    clear_previous: bool = True,
    db_path: str | Path = DEFAULT_DB_PATH,
    kb_dir: Path = DEFAULT_KB_DIR,
) -> dict[str, Any]:
    """
    Execute the multi-agent Campus Companion workflow for a project.

    Coordinates Planner -> Researcher -> Reviewer in order, maintains shared state,
    supports bounded revision loops when the Reviewer requests improvements, enforces
    MAX_STEPS, and persists all tasks, messages, statuses, and final results in SQLite.
    """
    init_db(db_path=db_path)
    project = get_project(project_id, db_path=db_path)
    if project is None:
        raise ValueError(f"Project with project_id={project_id} was not found.")

    resolved_max_steps = get_max_steps() if max_steps is None else int(max_steps)
    if resolved_max_steps < 1:
        raise ValueError("max_steps must be at least 1.")

    if clear_previous:
        clear_project_execution_data(project_id, db_path=db_path)

    mode = get_mode()
    update_project_status(project_id, PROJECT_STATUS_IN_PROGRESS, db_path=db_path)
    project = get_project(project_id, db_path=db_path)

    state: dict[str, Any] = {
        "project": project,
        "mode": mode,
        "max_steps": resolved_max_steps,
        "steps_used": 0,
        "pass_number": 1,
        "plan": None,
        "research": None,
        "review": None,
        "final_plan": "",
        "final_status": PROJECT_STATUS_IN_PROGRESS,
        "error": None,
        "step_trace": [],
    }

    previous_changes_signature: tuple[str, ...] | None = None
    reviewer_feedback: str | None = None
    requested_changes: list[str] | None = None

    try:
        while True:
            pass_num = state["pass_number"]

            # --- Step A: Planner Agent ---
            if state["steps_used"] >= resolved_max_steps:
                return _stop_for_step_limit(state, "Planner", db_path=db_path)

            if pass_num == 1:
                planner_prompt_msg = (
                    f"Starting Pass {pass_num} for '{project['topic']}' ({project['event_name']}). "
                    f"Expected outcome: {project['expected_outcome']}"
                )
            else:
                planner_prompt_msg = (
                    f"Triggering Pass {pass_num} revision with {len(requested_changes or [])} "
                    f"requested change(s) from Reviewer."
                )

            add_message(
                project_id=project_id,
                from_agent="Orchestrator",
                to_agent="Planner",
                message_content=planner_prompt_msg,
                db_path=db_path,
            )

            plan = run_planner(
                project,
                reviewer_feedback=reviewer_feedback,
                requested_changes=requested_changes,
            )
            state["steps_used"] += 1
            state["plan"] = plan
            state["step_trace"].append(
                {
                    "step": state["steps_used"],
                    "pass": pass_num,
                    "agent": "Planner",
                    "status": TASK_STATUS_COMPLETED,
                    "detail": f"Produced {len(plan['tasks'])} tasks.",
                }
            )
            _record_planner_tasks(project_id, pass_num, plan, db_path=db_path)
            add_message(
                project_id=project_id,
                from_agent="Planner",
                to_agent="Orchestrator",
                message_content=(
                    f"Pass {pass_num} plan created ({len(plan['tasks'])} tasks). "
                    f"Summary: {plan['summary']}"
                ),
                db_path=db_path,
            )

            # --- Step B: Researcher Agent ---
            if state["steps_used"] >= resolved_max_steps:
                return _stop_for_step_limit(state, "Researcher", db_path=db_path)

            research_tasks = [t for t in plan["tasks"] if t["category"] == "research"]
            add_message(
                project_id=project_id,
                from_agent="Orchestrator",
                to_agent="Researcher",
                message_content=(
                    f"Pass {pass_num}: Gathering grounded notes for {len(research_tasks)} "
                    f"research task(s) on topic '{project['topic']}'."
                ),
                db_path=db_path,
            )

            research = run_researcher(
                project,
                research_tasks=research_tasks,
                extra_document=extra_document,
                kb_dir=kb_dir,
            )
            state["steps_used"] += 1
            state["research"] = research

            research_found = research["status"] == "found"
            research_task_status = (
                TASK_STATUS_COMPLETED if research_found else TASK_STATUS_MISSING_INFO
            )
            research_output_text = (
                json.dumps(
                    {"notes": research["notes"], "sources": research["sources"]},
                    ensure_ascii=False,
                )
                if research_found
                else research["missing_reason"]
            )
            add_task(
                project_id=project_id,
                agent_name="Researcher",
                task_description=f"[Pass {pass_num}] Retrieve grounded notes for '{project['topic']}'",
                task_status=research_task_status,
                output=research_output_text,
                db_path=db_path,
            )
            state["step_trace"].append(
                {
                    "step": state["steps_used"],
                    "pass": pass_num,
                    "agent": "Researcher",
                    "status": research_task_status,
                    "detail": (
                        f"Found {len(research['sources'])} source(s)."
                        if research_found
                        else research["missing_reason"]
                    ),
                }
            )
            if research_found:
                doc_ids = ", ".join(s.get("doc_id", "") for s in research["sources"])
                research_msg = (
                    f"Pass {pass_num}: Found {len(research['sources'])} source(s) "
                    f"[{doc_ids}] and extracted {len(research['notes'])} note(s)."
                )
            else:
                research_msg = f"Pass {pass_num}: Missing research info — {research['missing_reason']}"
            add_message(
                project_id=project_id,
                from_agent="Researcher",
                to_agent="Orchestrator",
                message_content=research_msg,
                db_path=db_path,
            )

            # --- Step C: Reviewer Agent ---
            if state["steps_used"] >= resolved_max_steps:
                return _stop_for_step_limit(state, "Reviewer", db_path=db_path)

            draft_plan = {
                "summary": plan["summary"],
                "tasks": plan["tasks"],
                "research": research,
            }
            add_message(
                project_id=project_id,
                from_agent="Orchestrator",
                to_agent="Reviewer",
                message_content=(
                    f"Pass {pass_num}: Evaluating draft plan ({len(plan['tasks'])} tasks, "
                    f"research status='{research['status']}')."
                ),
                db_path=db_path,
            )

            review = run_reviewer(project, draft_plan)
            state["steps_used"] += 1
            state["review"] = review

            approved = review["verdict"] == "approved"
            review_task_status = (
                TASK_STATUS_COMPLETED if approved else TASK_STATUS_NEEDS_IMPROVEMENT
            )
            add_task(
                project_id=project_id,
                agent_name="Reviewer",
                task_description=f"[Pass {pass_num}] Review goal coverage, actionability, and source references",
                task_status=review_task_status,
                output=review["feedback"],
                db_path=db_path,
            )
            state["step_trace"].append(
                {
                    "step": state["steps_used"],
                    "pass": pass_num,
                    "agent": "Reviewer",
                    "status": review_task_status,
                    "detail": review["verdict"],
                }
            )
            add_message(
                project_id=project_id,
                from_agent="Reviewer",
                to_agent="Orchestrator",
                message_content=f"Pass {pass_num} Verdict: {review['verdict'].upper()}. {review['feedback']}",
                db_path=db_path,
            )

            # --- Decision & Shared-State Transition ---
            if approved:
                state["final_status"] = PROJECT_STATUS_COMPLETED
                update_project_status(project_id, PROJECT_STATUS_COMPLETED, db_path=db_path)
                final_plan = _format_final_plan(state)
                state["final_plan"] = final_plan
                save_result(
                    project_id=project_id,
                    final_plan=final_plan,
                    reviewer_feedback=review["feedback"],
                    db_path=db_path,
                )
                add_message(
                    project_id=project_id,
                    from_agent="Orchestrator",
                    to_agent="User",
                    message_content=(
                        f"Completed successfully in {state['steps_used']} step(s) "
                        f"({pass_num} pass(es)). Final plan approved and saved."
                    ),
                    db_path=db_path,
                )
                state["project"] = get_project(project_id, db_path=db_path)
                return state

            # If research is missing, Planner cannot invent sources — stop cleanly as needs_revision.
            if not research_found:
                state["final_status"] = PROJECT_STATUS_NEEDS_REVISION
                update_project_status(
                    project_id, PROJECT_STATUS_NEEDS_REVISION, db_path=db_path
                )
                final_plan = _format_final_plan(state)
                state["final_plan"] = final_plan
                save_result(
                    project_id=project_id,
                    final_plan=final_plan,
                    reviewer_feedback=review["feedback"],
                    db_path=db_path,
                )
                add_message(
                    project_id=project_id,
                    from_agent="Orchestrator",
                    to_agent="User",
                    message_content=(
                        "Stopped with status 'needs_revision': missing research information in local "
                        "knowledge base. Provide an approved input document or add a KB guide, then re-run."
                    ),
                    db_path=db_path,
                )
                state["project"] = get_project(project_id, db_path=db_path)
                return state

            # Guard against repeating the exact same requested changes with no progress.
            current_sig = tuple(review.get("requested_changes", []))
            if previous_changes_signature is not None and current_sig == previous_changes_signature:
                state["final_status"] = PROJECT_STATUS_NEEDS_REVISION
                update_project_status(
                    project_id, PROJECT_STATUS_NEEDS_REVISION, db_path=db_path
                )
                final_plan = _format_final_plan(state)
                state["final_plan"] = final_plan
                save_result(
                    project_id=project_id,
                    final_plan=final_plan,
                    reviewer_feedback=review["feedback"],
                    db_path=db_path,
                )
                add_message(
                    project_id=project_id,
                    from_agent="Orchestrator",
                    to_agent="User",
                    message_content=(
                        "Stopped with status 'needs_revision': Reviewer requested the same changes "
                        "after revision."
                    ),
                    db_path=db_path,
                )
                state["project"] = get_project(project_id, db_path=db_path)
                return state

            previous_changes_signature = current_sig
            reviewer_feedback = review["feedback"]
            requested_changes = review.get("requested_changes", [])
            state["pass_number"] += 1

    except Exception as exc:
        error_msg = f"Workflow failed at step {state['steps_used']}: {exc}"
        state["final_status"] = PROJECT_STATUS_FAILED
        state["error"] = error_msg
        add_task(
            project_id=project_id,
            agent_name="Orchestrator",
            task_description=f"Workflow execution (Pass {state['pass_number']})",
            task_status=TASK_STATUS_FAILED,
            output=error_msg,
            db_path=db_path,
        )
        add_message(
            project_id=project_id,
            from_agent="Orchestrator",
            to_agent="User",
            message_content=error_msg,
            db_path=db_path,
        )
        update_project_status(project_id, PROJECT_STATUS_FAILED, db_path=db_path)
        final_plan = _format_final_plan(state)
        state["final_plan"] = final_plan
        save_result(
            project_id=project_id,
            final_plan=final_plan,
            reviewer_feedback=error_msg,
            db_path=db_path,
        )
        state["project"] = get_project(project_id, db_path=db_path)
        return state
