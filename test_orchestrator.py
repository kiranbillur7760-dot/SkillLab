"""Plain verification script (no Streamlit) for testing the Orchestrator workflow."""

from __future__ import annotations

import os

# Force mock mode for deterministic offline testing.
os.environ["CAMPUS_MODE"] = "mock"

import orchestrator.workflow as workflow_module
from database.db import (
    PROJECT_STATUS_COMPLETED,
    PROJECT_STATUS_FAILED,
    PROJECT_STATUS_NEEDS_REVISION,
    PROJECT_STATUS_STOPPED_STEP_LIMIT,
    get_messages,
    get_project,
    get_tasks_for_project,
    init_db,
    list_projects,
)
from orchestrator.workflow import run_project
from seed_data import seed_sample_projects


def _load_seeded_projects() -> list[dict]:
    """Ensure campus_companion.db is initialized and seeded with the 3 test projects."""
    init_db()
    projects = sorted(list_projects(), key=lambda p: p["project_id"])
    if len(projects) < 3:
        seed_sample_projects()
        projects = sorted(list_projects(), key=lambda p: p["project_id"])
    return projects[:3]


def _print_result(name: str, passed: bool, detail: str) -> None:
    """Print a standardized PASS/FAIL line."""
    tag = "PASS" if passed else "FAIL"
    print(f"[{tag}] {name}: {detail}")


def main() -> None:
    """Run all 6 required Orchestrator verification checks in mock mode."""
    projects = _load_seeded_projects()
    p1, p2, p3 = projects[0], projects[1], projects[2]

    print("=" * 72)
    print("ORCHESTRATOR VERIFICATION TESTS (MOCK MODE)")
    print("=" * 72)

    # 1. Project 1: completed in 3 steps
    r1_first = run_project(p1["project_id"])
    t1_first = len(get_tasks_for_project(p1["project_id"]))
    m1_first = len(get_messages(p1["project_id"]))
    ok_1 = (
        r1_first["final_status"] == PROJECT_STATUS_COMPLETED
        and r1_first["step_count"] == 3
    )
    _print_result(
        "Test 1 - Project 1 (Aarav Nair)",
        ok_1,
        f"status={r1_first['final_status']}, steps={r1_first['step_count']}",
    )

    # 2. Project 1 re-run idempotency: same number of tasks and messages
    r1_second = run_project(p1["project_id"])
    t1_second = len(get_tasks_for_project(p1["project_id"]))
    m1_second = len(get_messages(p1["project_id"]))
    ok_dup = (
        r1_second["final_status"] == PROJECT_STATUS_COMPLETED
        and t1_first == t1_second
        and m1_first == m1_second
    )
    _print_result(
        "Test 2 - Re-run Project 1 Twice (No Duplicates)",
        ok_dup,
        f"tasks={t1_first}->{t1_second}, messages={m1_first}->{m1_second}",
    )

    # 3. Project 2: missing research -> needs_revision in 3 steps, no revision loop
    r2 = run_project(p2["project_id"])
    ok_2 = (
        r2["final_status"] == PROJECT_STATUS_NEEDS_REVISION
        and r2["step_count"] == 3
        and r2["revision_count"] == 0
    )
    _print_result(
        "Test 3 - Project 2 (Priya Sharma, Missing Research)",
        ok_2,
        f"status={r2['final_status']}, steps={r2['step_count']}, revisions={r2['revision_count']}",
    )

    # 4. Project 3 with max_steps=4: stopped_step_limit, 4 steps, warning in agent_messages
    r3_limit = run_project(p3["project_id"], max_steps=4)
    msgs_limit = get_messages(p3["project_id"])
    has_warning = any(
        m["from_agent"] == "Orchestrator"
        and m["to_agent"] == "System"
        and "step limit" in m["message_content"].lower()
        for m in msgs_limit
    )
    ok_limit = (
        r3_limit["final_status"] == PROJECT_STATUS_STOPPED_STEP_LIMIT
        and r3_limit["step_count"] == 4
        and has_warning
    )
    _print_result(
        "Test 4 - Project 3 with max_steps=4",
        ok_limit,
        f"status={r3_limit['final_status']}, steps={r3_limit['step_count']}, warning_logged={has_warning}",
    )

    # 5. Project 3 full run (default max_steps=6): completed in 6 steps, 1 revision
    r3_full = run_project(p3["project_id"])
    ok_3 = (
        r3_full["final_status"] == PROJECT_STATUS_COMPLETED
        and r3_full["step_count"] == 6
        and r3_full["revision_count"] == 1
    )
    _print_result(
        "Test 5 - Project 3 (Rohan Kulkarni, Revision -> Approved)",
        ok_3,
        f"status={r3_full['final_status']}, steps={r3_full['step_count']}, revisions={r3_full['revision_count']}",
    )

    # 6. Simulated agent failure: clean 'failed' status and message with no stack trace
    original_researcher = workflow_module.run_researcher

    def _failing_researcher(*args, **kwargs):
        raise RuntimeError("Simulated KB read timeout")

    try:
        workflow_module.run_researcher = _failing_researcher
        r_fail = run_project(p1["project_id"])
        p1_after = get_project(p1["project_id"])
        tasks_fail = get_tasks_for_project(p1["project_id"])
        msgs_fail = get_messages(p1["project_id"])
        no_traceback = (
            "Traceback" not in r_fail["message"]
            and all("Traceback" not in (t["output"] or "") for t in tasks_fail)
            and all("Traceback" not in m["message_content"] for m in msgs_fail)
        )
        ok_fail = (
            r_fail["final_status"] == PROJECT_STATUS_FAILED
            and p1_after is not None
            and p1_after["status"] == PROJECT_STATUS_FAILED
            and no_traceback
        )
        _print_result(
            "Test 6 - Simulated Agent Failure",
            ok_fail,
            f"status={r_fail['final_status']}, msg='{r_fail['message']}'",
        )
    finally:
        # Restore the real agent and restore Project 1 to clean completed state.
        workflow_module.run_researcher = original_researcher
        run_project(p1["project_id"])

    # Print full agent_messages trace for Project 3 (for screenshot evidence).
    print("\n" + "=" * 72)
    print(f"FULL AGENT_MESSAGES TRACE FOR PROJECT #{p3['project_id']} ({p3['student_name']})")
    print("=" * 72)
    p3_messages = get_messages(p3["project_id"])
    for msg in p3_messages:
        print(
            f"[{msg['message_id']}] {msg['created_at']} | "
            f"{msg['from_agent']} -> {msg['to_agent']}: {msg['message_content']}"
        )


if __name__ == "__main__":
    main()
